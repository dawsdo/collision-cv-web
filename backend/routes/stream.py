import logging
import time

import cv2
import numpy as np
from flask import request
from flask_socketio import emit

from ml.detector import get_detector
from ml.live import LiveSessions

logger = logging.getLogger(__name__)

sessions = LiveSessions()


def _read_frame(data) -> tuple[int, bytes | None]:
    """Pull (frame_id, jpeg_bytes) out of a client message, without trusting it."""
    if not isinstance(data, dict):
        return -1, None
    frame_id = data.get("frame_id")
    if not isinstance(frame_id, int) or isinstance(frame_id, bool):
        frame_id = -1
    frame = data.get("frame")
    return frame_id, frame if isinstance(frame, bytes) and frame else None


def register_stream_handlers(socketio):
    @socketio.on("connect")
    def on_connect():
        logger.info("Client connected: %s", request.sid)
        sessions.open(request.sid)
        emit("connected", {"sid": request.sid})

    @socketio.on("disconnect")
    def on_disconnect():
        logger.info("Client disconnected: %s", request.sid)
        sessions.close(request.sid)

    @socketio.on("frame")
    def on_frame(data):
        arrived_at = time.monotonic()
        frame_id, frame_bytes = _read_frame(data)

        session = sessions.get(request.sid)
        if session is None:
            return  # the client disconnected while this frame was on its way

        # Always answer a frame that is turned away. The client waits for a reply
        # before it sends another, so a silent drop would stop its stream.
        reason = session.claim(arrived_at)
        if reason is not None:
            emit("frame_throttled", {"frame_id": frame_id, "reason": reason})
            return

        try:
            image = None
            if frame_bytes is not None:
                np_arr = np.frombuffer(frame_bytes, dtype=np.uint8)
                image = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
            if image is None:
                emit(
                    "detection_error", {"frame_id": frame_id, "error": "corrupt frame"}
                )
                return

            height, width = image.shape[:2]
            detector = get_detector()

            t0 = time.perf_counter()
            detections = detector.detect(image)
            inference_time_ms = (time.perf_counter() - t0) * 1000

            emit(
                "detections",
                {
                    "frame_id": frame_id,
                    **session.analyze(detections, arrived_at, (width, height)),
                    "width": width,
                    "height": height,
                    "inference_time_ms": round(inference_time_ms, 2),
                },
            )
        except Exception:
            # The details stay in the server log; clients get a generic message.
            logger.exception("Error processing frame %d", frame_id)
            emit(
                "detection_error", {"frame_id": frame_id, "error": "processing failed"}
            )
        finally:
            session.release()
