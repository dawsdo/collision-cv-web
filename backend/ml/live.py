"""Per-connection state for live webcam mode."""

import threading

MAX_FRAMES_PER_SECOND = 15
MIN_FRAME_INTERVAL = 1 / MAX_FRAMES_PER_SECOND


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
