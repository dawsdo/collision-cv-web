"""Per-connection state for live webcam mode."""

import threading

from ml.collision import compute_collision_risks
from ml.perimeter import compute_proximity_pairs
from ml.tracker import IoUTracker

MAX_FRAMES_PER_SECOND = 15
MIN_FRAME_INTERVAL = 1 / MAX_FRAMES_PER_SECOND

# The tracker measures time in frames, and its noise settings are tuned for
# uploaded video, which is sampled 3 times a second. Live frames come faster and
# unevenly, so the real time between them is converted to that same unit. Both
# modes then share one set of settings and one meaning of velocity.
TRACKER_FRAME_SECONDS = 1 / 3

# After a pause this long (a stalled camera, a hidden tab) old positions say
# little about new ones, so tracking starts over instead of guessing.
MAX_TRACKING_GAP_SECONDS = 2.0

# How long an object is tracked, in tracker frames, before it can cause a warning.
# At live frame rates its first few boxes are so close together in time that a
# pixel or two of jitter looks like fast motion. Video needs no such rule: its
# second look at an object is already a whole frame later.
MIN_WARNING_AGE = 1.0


class LiveSession:
    """
    State for one live connection, created on connect and dropped on disconnect.

    Socket.IO runs each event in its own thread, so one client can have several
    frames arriving at once. claim() lets one frame through at a time and turns
    the rest away, which keeps threads from queueing up behind the model.
    """

    def __init__(self):
        self._busy = threading.Lock()
        self._last_arrival: float | None = None
        self._tracker = IoUTracker()
        self._last_tracked: float | None = None

    def claim(self, arrived_at: float) -> str | None:
        """
        Try to start work on a frame that arrived at `arrived_at` (seconds).

        Returns None if the caller may go ahead, and must call release() after.
        Otherwise returns why the frame was turned away: "busy" while another
        frame is being processed, or "rate" if it came too soon after the last.
        """
        if not self._busy.acquire(blocking=False):
            return "busy"
        last = self._last_arrival
        if last is not None and arrived_at - last < MIN_FRAME_INTERVAL:
            self._busy.release()
            return "rate"
        self._last_arrival = arrived_at
        return None

    def release(self) -> None:
        self._busy.release()

    def analyze(
        self, detections: list[dict], arrived_at: float, frame_size: tuple[int, int]
    ) -> dict:
        """
        Track one frame's detections and look for close or closing pairs.

        Call between claim() and release(), with the same arrival time and the
        frame's (width, height). Returns the same three fields that uploaded video
        has for each sampled frame.
        """
        elapsed = TRACKER_FRAME_SECONDS
        if self._last_tracked is not None:
            elapsed = arrived_at - self._last_tracked
            if elapsed > MAX_TRACKING_GAP_SECONDS:
                self._tracker.clear()
        self._last_tracked = arrived_at

        tracked = self._tracker.update(detections, elapsed / TRACKER_FRAME_SECONDS)
        ages = self._tracker.ages()
        settled = [det for det in tracked if ages[det["id"]] >= MIN_WARNING_AGE]
        return {
            "detections": tracked,
            "proximity": compute_proximity_pairs(tracked),
            "collisions": compute_collision_risks(
                settled,
                self._tracker.velocities(),
                TRACKER_FRAME_SECONDS,
                frame_size,
            ),
        }


class LiveSessions:
    """The open live sessions, keyed by Socket.IO session id."""

    def __init__(self):
        self._by_sid: dict[str, LiveSession] = {}
        self._lock = threading.Lock()

    def open(self, sid: str) -> None:
        with self._lock:
            self._by_sid[sid] = LiveSession()

    def close(self, sid: str) -> None:
        with self._lock:
            self._by_sid.pop(sid, None)

    def get(self, sid: str) -> LiveSession | None:
        with self._lock:
            return self._by_sid.get(sid)

    def __len__(self) -> int:
        with self._lock:
            return len(self._by_sid)
