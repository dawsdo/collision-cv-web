import io
import tempfile

import cv2
import numpy as np
import pytest
from flask import Flask

from routes import upload
from routes.filetype import sniff_kind


class FakeDetector:
    """
    Reads boxes straight out of the frame, so no model weights are needed: every
    bright blob on the dark background counts as a car.
    """

    def detect(self, image):
        mask = (cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) > 128).astype(np.uint8)
        count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
        boxes = [stats[i][:4].tolist() for i in range(1, count)]
        return [
            {"class": "car", "confidence": 0.9, "bbox": [x, y, x + w, y + h]}
            for x, y, w, h in sorted(boxes)
            if w * h > 400
        ]


@pytest.fixture
def temp_files(monkeypatch, tmp_path):
    """Send the route's temp files to a folder the test can look in."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    return tmp_path


@pytest.fixture
def client(monkeypatch, temp_files):
    monkeypatch.setattr(upload, "get_detector", FakeDetector)
    app = Flask(__name__)
    app.register_blueprint(upload.upload_bp)
    return app.test_client()


def post(client, content, filename):
    return client.post("/api/upload", data={"file": (io.BytesIO(content), filename)})


def picture(ext, *centers):
    image = np.zeros((240, 640, 3), dtype=np.uint8)
    for x in centers:
        cv2.rectangle(image, (x - 30, 90), (x + 30, 150), (255, 255, 255), -1)
    ok, buffer = cv2.imencode(ext, image)
    assert ok
    return buffer.tobytes()


def video(tmp_path, seconds, paths, fps=30):
    """An mp4 where each path maps seconds to the center of one white square."""
    target = tmp_path / "source.mp4"
    writer = cv2.VideoWriter(
        str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 240)
    )
    assert writer.isOpened()
    for i in range(round(seconds * fps)):
        centers = [round(path(i / fps)) for path in paths]
        frame = cv2.imdecode(
            np.frombuffer(picture(".png", *centers), np.uint8), cv2.IMREAD_COLOR
        )
        writer.write(frame)
    writer.release()
    content = target.read_bytes()
    target.unlink()
    return content


# --- file checks -----------------------------------------------------------


@pytest.mark.parametrize(
    ("head", "kind"),
    [
        (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01", "image"),
        (b"\x89PNG\r\n\x1a\n\x00\x00\x00\r", "image"),
        (b"\x00\x00\x00\x20ftypisom", "video"),
        (b"\x00\x00\x00\x14ftypqt  ", "video"),
        (b"\x00\x00\x00\x08wide\x00\x00\x00\x00", "video"),
        (b"\x1a\x45\xdf\xa3\x9fB\x86\x81\x01B\xf7\x81", "video"),
        (b"GIF89a\x01\x00\x01\x00\x80\x00", None),
        (b"MZ\x90\x00", None),
        (b"", None),
    ],
)
def test_sniff_kind(head, kind):
    assert sniff_kind(head) == kind


def test_missing_file_is_rejected(client):
    assert client.post("/api/upload").status_code == 400


def test_unsupported_extension_is_rejected(client):
    response = post(client, picture(".png"), "photo.gif")
    assert response.status_code == 400
    assert "Unsupported file type" in response.json["error"]


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"MZ\x90\x00" + b"\x00" * 100, "photo.jpg"),
        (b"<html></html>", "clip.mp4"),
        (b"", "photo.png"),
    ],
)
def test_content_that_does_not_match_the_name_is_rejected(client, content, filename):
    response = post(client, content, filename)
    assert response.status_code == 400
    assert "isn't really" in response.json["error"]


def test_an_image_named_as_a_video_is_rejected(client):
    assert post(client, picture(".png"), "clip.mp4").status_code == 400


def test_a_png_named_jpg_is_still_accepted(client):
    assert post(client, picture(".png", 100), "photo.jpg").status_code == 200


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"\xff\xd8\xff" + b"\x00" * 50, "photo.jpg"),
        (b"\x00\x00\x00\x20ftypisom" + b"\x00" * 50, "clip.mp4"),
    ],
)
def test_broken_files_get_a_clear_error_and_leave_nothing_behind(
    client, temp_files, content, filename
):
    response = post(client, content, filename)
    assert response.status_code == 400
    assert "can't be read" in response.json["error"]
    assert list(temp_files.iterdir()) == []


def test_errors_do_not_reveal_internals(client, monkeypatch, temp_files):
    class Broken:
        def detect(self, image):
            raise RuntimeError("secret path C:\\models")

    monkeypatch.setattr(upload, "get_detector", Broken)
    response = post(client, picture(".png"), "photo.png")
    assert response.status_code == 500
    assert response.json == {"error": "Processing failed"}
    assert list(temp_files.iterdir()) == []


# --- results ---------------------------------------------------------------


def test_image_result(client):
    data = post(client, picture(".png", 100, 400), "photo.png").json
    assert (data["type"], data["width"], data["height"]) == ("image", 640, 240)
    assert [d["class"] for d in data["detections"]] == ["car", "car"]


# Sampled every 10th frame at 30 fps, and every single frame at 5 fps.
@pytest.mark.parametrize(("fps", "sampled"), [(30, 6), (5, 10)])
def test_video_warns_about_two_cars_driving_at_each_other(
    client, temp_files, fps, sampled
):
    # Edges start 400 px apart and close at 160 px a second, so they touch at 2.5 s.
    paths = [lambda t: 90 + 80 * t, lambda t: 550 - 80 * t]
    content = video(temp_files, 2, paths, fps)
    data = post(client, content, "clip.mp4").json
    assert data["type"] == "video"
    assert data["duration"] == pytest.approx(2, abs=0.05)
    assert len(data["frames"]) == sampled
    assert all([d["id"] for d in f["detections"]] == [1, 2] for f in data["frames"])
    last = data["frames"][-1]
    assert last["collisions"][0]["ttc"] == pytest.approx(
        2.5 - last["timestamp"], abs=0.15
    )
    assert list(temp_files.iterdir()) == []


def test_video_does_not_warn_about_parked_cars(client, temp_files):
    content = video(temp_files, 2, [lambda t: 200, lambda t: 300])
    data = post(client, content, "clip.mp4").json
    assert all(len(f["proximity"]) == 1 for f in data["frames"])
    assert all(f["collisions"] == [] for f in data["frames"])


def test_video_over_the_time_limit_is_rejected(client, monkeypatch, temp_files):
    monkeypatch.setattr(upload, "MAX_VIDEO_SECONDS", 1)
    content = video(temp_files, 2, [lambda t: 200])
    response = post(client, content, "clip.mp4")
    assert response.status_code == 400
    assert "limit" in response.json["error"]
    assert list(temp_files.iterdir()) == []


class VideoWithoutLength:
    """Wraps a real capture, but reports no length, as WebM recordings can."""

    def __init__(self, path):
        self.real = REAL_CAPTURE(path)

    def get(self, prop):
        if prop == cv2.CAP_PROP_FRAME_COUNT:
            return -2.7670116110564326e17  # what OpenCV returned for such a file
        return self.real.get(prop)

    def __getattr__(self, name):
        return getattr(self.real, name)


REAL_CAPTURE = cv2.VideoCapture


def test_video_without_a_stated_length(client, monkeypatch, temp_files):
    monkeypatch.setattr(cv2, "VideoCapture", VideoWithoutLength)
    content = video(temp_files, 2, [lambda t: 200])
    assert post(client, content, "clip.webm").json["duration"] == pytest.approx(2)
    monkeypatch.setattr(upload, "MAX_VIDEO_SECONDS", 1)
    response = post(client, content, "clip.webm")
    assert response.status_code == 400
    assert "limit" in response.json["error"]
