import logging
import os
import tempfile

import cv2
from flask import Blueprint, jsonify, request

from ml.collision import compute_collision_risks
from ml.detector import get_detector
from ml.perimeter import compute_proximity_pairs
from ml.tracker import IoUTracker
from routes.filetype import SIGNATURE_BYTES, sniff_kind

logger = logging.getLogger(__name__)

upload_bp = Blueprint("upload", __name__)

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".mp4", ".mov", ".webm"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_VIDEO_SECONDS = 60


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
        duration = total_frames / fps if total_frames > 0 else None
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        too_long = jsonify({"error": f"Video exceeds {MAX_VIDEO_SECONDS}s limit"}), 400
        if duration is not None and duration > MAX_VIDEO_SECONDS:
            return too_long

        frame_interval = max(1, int(fps / 3))  # sample 3 frames per second
        # Real seconds between sampled frames; matches the tracker's velocity step.
        dt = frame_interval / fps
        tracker = IoUTracker()
        frames = []
        frame_idx = 0

        while True:
            ret, frame = cap.read()
            if not ret:
                break
            # The stated length can be missing or wrong, so check as it goes too.
            if frame_idx / fps > MAX_VIDEO_SECONDS:
                return too_long
            if frame_idx % frame_interval == 0:
                timestamp = frame_idx / fps
                detections = detector.detect(frame)
                tracked = tracker.update(detections)
                proximity = compute_proximity_pairs(tracked)
                collisions = compute_collision_risks(
                    tracked, tracker.velocities(), dt, (width, height)
                )
                frames.append(
                    {
                        "timestamp": round(timestamp, 3),
                        "detections": tracked,
                        "proximity": proximity,
                        "collisions": collisions,
                    }
                )
            frame_idx += 1

        return jsonify(
            {
                "type": "video",
                "frames": frames,
                "duration": round(duration or frame_idx / fps, 3),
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
