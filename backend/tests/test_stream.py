import cv2
import numpy as np
import pytest
from flask import Flask
from flask_socketio import SocketIO

from routes import stream


class FakeDetector:
    """Returns a queue of canned results, so no model weights are needed."""

    def __init__(self):
        self.results = []
        self.clock = Clock()
        self.takes = 0.0  # seconds that detection seems to last
        self.seen_shapes = []

    def detect(self, image):
        self.seen_shapes.append(image.shape)
        self.clock.now += self.takes
        result = self.results.pop(0) if self.results else []
        if isinstance(result, Exception):
            raise result
        return result


class Clock:
    """Replaces the time module in the handler, so tests control frame timing."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now

    def perf_counter(self):
        return self.now


@pytest.fixture
def detector(monkeypatch):
    fake = FakeDetector()
    monkeypatch.setattr(stream, "get_detector", lambda: fake)
    return fake


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setattr(stream, "time", fake)
    return fake


@pytest.fixture
def connect(detector, clock):
    detector.clock = clock
    app = Flask(__name__)
    socketio = SocketIO(app)
    stream.register_stream_handlers(socketio)
    clients = []

    def _connect():
        client = socketio.test_client(app)
        client.get_received()  # discard the "connected" greeting
        clients.append(client)
        return client

    yield _connect
    for client in clients:
        if client.is_connected():
            client.disconnect()


def jpeg(width=64, height=48):
    ok, buffer = cv2.imencode(".jpg", np.zeros((height, width, 3), dtype=np.uint8))
    assert ok
    return buffer.tobytes()


def send(client, frame_id=0, frame=None):
    """Send one frame and return the server's single reply as (event, payload)."""
    client.emit("frame", {"frame_id": frame_id, "frame": frame or jpeg()})
    return only_reply(client)


def only_reply(client):
    received = client.get_received()
    assert len(received) == 1
    return received[0]["name"], received[0]["args"][0]


def test_frame_is_decoded_and_answered(connect, detector):
    car = {"class": "car", "confidence": 0.9, "bbox": [1, 2, 30, 40]}
    detector.results = [[car]]
    event, data = send(connect(), frame_id=7)
    assert event == "detections"
    assert detector.seen_shapes == [(48, 64, 3)]
    assert (data["frame_id"], data["width"], data["height"]) == (7, 64, 48)
    assert data["detections"] == [{**car, "id": 1}]
    assert data["proximity"] == []
    assert data["collisions"] == []


def cars_at(*centers):
    return [
        {"class": "car", "confidence": 0.9, "bbox": [x - 30, 100, x + 30, 160]}
        for x in centers
    ]


def test_cars_driving_at_each_other_get_a_warning(connect, detector, clock):
    client = connect()
    # 60 px a second each way, seen every 0.2 s.
    detector.results = [cars_at(100 + 12 * i, 380 - 12 * i) for i in range(6)]
    for frame_id in range(6):
        event, data = send(client, frame_id, jpeg(640, 480))
        clock.now += 0.2
    assert event == "detections"
    assert [d["id"] for d in data["detections"]] == [1, 2]
    assert [(p["id_a"], p["id_b"]) for p in data["proximity"]] == [(1, 2)]
    # Edges 100 px apart now, closing at 120 px a second.
    assert data["collisions"][0]["ttc"] == pytest.approx(100 / 120, abs=0.1)


def test_timing_uses_arrival_not_when_detection_finished(connect, detector, clock):
    client = connect()
    detector.results = [cars_at(100 + 12 * i, 380 - 12 * i) for i in range(6)]
    for frame_id in range(6):
        # Detection gets slower and slower, but the frames still come 0.2 s apart.
        sent_at, detector.takes = clock.now, 0.03 * frame_id
        _, data = send(client, frame_id, jpeg(640, 480))
        clock.now = sent_at + 0.2
    assert data["collisions"][0]["ttc"] == pytest.approx(100 / 120, abs=0.06)


def test_clients_are_tracked_separately(connect, detector):
    detector.results = [cars_at(100, 400), cars_at(100)]
    first, second = connect(), connect()
    assert [d["id"] for d in send(first)[1]["detections"]] == [1, 2]
    assert [d["id"] for d in send(second)[1]["detections"]] == [1]


def test_reconnecting_starts_tracking_over(connect, detector):
    detector.results = [cars_at(100, 400), cars_at(400)]
    client = connect()
    send(client)
    client.disconnect()
    client.connect()
    client.get_received()
    assert [d["id"] for d in send(client)[1]["detections"]] == [1]


def test_early_frame_gets_a_throttled_reply(connect, detector, clock):
    client = connect()
    send(client, frame_id=1)
    clock.now += 0.01
    assert send(client, frame_id=2) == (
        "frame_throttled",
        {"frame_id": 2, "reason": "rate"},
    )
    assert len(detector.seen_shapes) == 1


def test_one_client_does_not_use_up_anothers_rate(connect):
    first, second = connect(), connect()
    assert send(first)[0] == "detections"
    assert send(second)[0] == "detections"


@pytest.mark.parametrize(
    ("message", "frame_id"),
    [
        ({"frame_id": 3, "frame": b"not a jpeg"}, 3),
        ({"frame_id": 3, "frame": b""}, 3),
        ({"frame_id": 3, "frame": "text"}, 3),
        ({"frame_id": 3}, 3),
        ({"frame_id": "3", "frame": b"x"}, -1),
        ("not a dict", -1),
    ],
)
def test_bad_messages_get_an_error_reply(connect, message, frame_id):
    client = connect()
    client.emit("frame", message)
    assert only_reply(client) == (
        "detection_error",
        {"frame_id": frame_id, "error": "corrupt frame"},
    )


def test_a_failure_is_reported_without_details_and_frees_the_session(
    connect, detector, clock
):
    detector.results = [RuntimeError("secret path C:\\models")]
    client = connect()
    assert send(client, frame_id=1) == (
        "detection_error",
        {"frame_id": 1, "error": "processing failed"},
    )
    clock.now += 1
    assert send(client, frame_id=2)[0] == "detections"


def test_session_is_removed_on_disconnect(connect):
    client = connect()
    before = len(stream.sessions)
    client.disconnect()
    assert len(stream.sessions) == before - 1
