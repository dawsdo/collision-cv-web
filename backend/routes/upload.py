import logging
import os
import tempfile

import cv2
from flask import Blueprint, jsonify, request

from ml.collision import compute_collision_risks
from ml.detector import get_detector
from ml.perimeter import compute_proximity_pairs
from ml.tracker import (
    MAX_TRACKING_GAP_SECONDS,
    TRACKER_FRAME_SECONDS,
    IoUTracker,
)
from routes.filetype import SIGNATURE_BYTES, sniff_kind

logger = logging.getLogger(__name__)

upload_bp = Blueprint("upload", __name__)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".mp4", ".mov", ".webm"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_VIDEO_SECONDS = 60
# Timestamps are rounded in the file, so a frame may seem to come this much early.
TIMESTAMP_ROUNDING_SECONDS = 0.002


@upload_bp.post("/api/upload")
def upload():
    file = request.files.get("file")
    if not file:
        return jsonify({"error": "No file provided"}), 400

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        return jsonify(
            {
                "error": f"Unsupported file type '{ext}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            }
        ), 400

    # The name is only a claim, so check that the content is an image or video too.
    head = file.stream.read(SIGNATURE_BYTES)
    file.stream.seek(0)
    expected_kind = "image" if ext in IMAGE_EXTENSIONS else "video"
    if sniff_kind(head) != expected_kind:
        kinds = "a JPEG or PNG image" if expected_kind == "image" else "a video"
        return jsonify({"error": f"This {ext} file isn't really {kinds}"}), 400

    tmp_path = None
    cap = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp_path = tmp.name
            file.save(tmp_path)

        detector = get_detector()

        if ext in IMAGE_EXTENSIONS:
            image = cv2.imread(tmp_path)
            if image is None:
                return jsonify({"error": "This image can't be read"}), 400
            height, width = image.shape[:2]
            detections = detector.detect(image)
            return jsonify(
                {
                    "type": "image",
                    "detections": detections,
                    "width": width,
                    "height": height,
                }
            )

        # Video processing
        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            return jsonify({"error": "This video can't be read"}), 400
        fps = cap.get(cv2.CAP_PROP_FPS) or 30
        # Some files, such as WebM recorded in a browser, don't say how long they
        # are, and OpenCV then reports a negative count.
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        stated_seconds = total_frames / fps if total_frames > 0 else 0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        too_long = jsonify({"error": f"Video exceeds {MAX_VIDEO_SECONDS}s limit"}), 400
        if stated_seconds > MAX_VIDEO_SECONDS:
            return too_long

        # Time comes from each frame's own timestamp, never from counting frames.
        # Phones and browsers record at an uneven rate, and the rate stated in the
        # file can be far off: 1000 fps is common for WebM recorded in a browser.
        tracker = IoUTracker()
        frames = []
        now = None  # seconds into the video of the current frame
        frame_seconds = 1 / fps  # how long the latest frame lasted
        next_sample = 0.0
        last_tracked = None

        # grab() moves to the next frame without the cost of converting it to an
        # image, which only the sampled ones need.
        while cap.grab():
            previous, now = now, cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if previous is not None:
                if now <= previous:  # no usable timestamp, so fall back on the rate
                    now = previous + 1 / fps
                frame_seconds = now - previous
            # The stated length can be missing or wrong, so check as it goes too.
            if now > MAX_VIDEO_SECONDS:
                return too_long
            if now + TIMESTAMP_ROUNDING_SECONDS < next_sample:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                continue

            # Aim for even steps, but don't rush to catch up after a late frame: two
            # samples close together say little about speed.
            next_sample += TRACKER_FRAME_SECONDS
            if next_sample < now + TRACKER_FRAME_SECONDS / 2:
                next_sample = now + TRACKER_FRAME_SECONDS

            elapsed = TRACKER_FRAME_SECONDS
            if last_tracked is not None:
                elapsed = now - last_tracked
                if elapsed > MAX_TRACKING_GAP_SECONDS:
                    tracker.clear()
            last_tracked = now

            tracked = tracker.update(
                detector.detect(frame), elapsed / TRACKER_FRAME_SECONDS
            )
            frames.append(
                {
                    "timestamp": round(now, 3),
                    "detections": tracked,
                    "proximity": compute_proximity_pairs(tracked),
                    "collisions": compute_collision_risks(
                        tracked,
                        tracker.velocities(),
                        TRACKER_FRAME_SECONDS,
                        (width, height),
                    ),
                }
            )

        if now is None:
            return jsonify({"error": "This video can't be read"}), 400

        return jsonify(
            {
                "type": "video",
                "frames": frames,
                "duration": round(now + frame_seconds, 3),
                "width": width,
                "height": height,
            }
        )

    except Exception:
        # The details stay in the server log; clients get a generic message.
        logger.exception("Upload processing failed")
        return jsonify({"error": "Processing failed"}), 500
    finally:
        # Release first: Windows won't delete a file that is still open.
        if cap is not None:
            cap.release()
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
