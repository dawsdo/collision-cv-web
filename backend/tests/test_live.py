import itertools
import random

import pytest

from ml.live import (
    MAX_TRACKING_GAP_SECONDS,
    MIN_FRAME_INTERVAL,
    LiveSession,
    LiveSessions,
)

# --- frame limits ----------------------------------------------------------


def test_first_frame_is_accepted():
    assert LiveSession().claim(100.0) is None


def test_second_frame_is_turned_away_while_the_first_is_processed():
    session = LiveSession()
    session.claim(100.0)
    assert session.claim(105.0) == "busy"
    session.release()
    assert session.claim(105.0) is None


def test_frames_closer_than_the_limit_are_turned_away():
    session = LiveSession()
    session.claim(100.0)
    session.release()
    assert session.claim(100.0 + MIN_FRAME_INTERVAL * 0.9) == "rate"
    # A turned-away frame neither holds the session nor restarts the clock.
    assert session.claim(100.0 + MIN_FRAME_INTERVAL * 1.1) is None


def test_the_apps_own_capture_rate_is_never_limited():
    session = LiveSession()
    for i in range(50):
        assert session.claim(100.0 + i * 0.1) is None
        session.release()


def test_faster_clients_are_held_to_fifteen_frames_a_second():
    session = LiveSession()
    accepted = 0
    for i in range(1000):  # ten seconds at 100 frames a second
        if session.claim(i * 0.01) is None:
            accepted += 1
            session.release()
    assert accepted <= 150


# --- tracking and warnings -------------------------------------------------


def car(cx, cy=130, size=60):
    half = size / 2
    return {
        "class": "car",
        "confidence": 0.9,
        "bbox": [round(cx - half), cy - half, round(cx + half), cy + half],
    }


def drive(session, gaps, *paths):
    """
    Run a session over frames `gaps` seconds apart. Each path maps the time to
    one car's center. Returns the last result and the time it was seen.
    """
    now, result = 0.0, None
    for gap in gaps:
        now += gap
        result = session.analyze([car(path(now)) for path in paths], 500.0 + now)
    return result, now


FRAME_GAPS = {
    "10 fps": [0.1] * 14,
    "5 fps": [0.2] * 7,
    "3 fps, as in uploaded video": [1 / 3] * 5,
    "uneven": [0.1, 0.3, 0.1, 0.2, 0.4, 0.1, 0.2],
}


@pytest.mark.parametrize("gaps", FRAME_GAPS.values(), ids=FRAME_GAPS.keys())
def test_time_to_contact_is_in_real_seconds_at_any_frame_rate(gaps):
    # Two cars, each moving at 60 px a second, that meet at 2.5 seconds.
    result, now = drive(
        LiveSession(), gaps, lambda t: 100 + 60 * t, lambda t: 400 - 60 * t
    )
    assert result["collisions"][0]["ttc"] == pytest.approx(2.5 - now, abs=0.15)


@pytest.mark.parametrize("gaps", FRAME_GAPS.values(), ids=FRAME_GAPS.keys())
@pytest.mark.parametrize(
    "paths",
    [
        (lambda t: 100, lambda t: 200),  # parked
        (lambda t: 100 + 80 * t, lambda t: 200 + 80 * t),  # side by side
        (lambda t: 200 - 25 * t, lambda t: 280 + 25 * t),  # moving apart
    ],
    ids=["parked", "side by side", "moving apart"],
)
def test_close_cars_that_are_not_closing_get_no_warning(gaps, paths):
    result, _ = drive(LiveSession(), gaps, *paths)
    assert len(result["proximity"]) == 1
    assert result["collisions"] == []


def test_box_jitter_on_new_objects_gets_no_warning():
    # Two people stand still while each box edge wobbles by a few pixels, as it
    # does in a dim webcam picture. Checked on every frame of many short sessions.
    rng = random.Random(7)
    warned = 0
    for _ in range(200):
        session = LiveSession()
        for i in range(10):
            boxes = [car(cx) for cx in (100, 200)]
            for box in boxes:
                box["bbox"] = [round(edge + rng.gauss(0, 3)) for edge in box["bbox"]]
            warned += bool(session.analyze(boxes, i * 0.1)["collisions"])
    assert warned <= 2


def test_ids_hold_across_uneven_frames():
    session, seen = LiveSession(), set()
    for now in itertools.accumulate(FRAME_GAPS["uneven"] * 3):
        result = session.analyze([car(100 + 90 * now)], now)
        seen.add(result["detections"][0]["id"])
    assert seen == {1}


def test_a_long_pause_starts_tracking_over():
    session = LiveSession()
    session.analyze([car(100)], 10.0)
    session.analyze([car(100)], 10.0 + MAX_TRACKING_GAP_SECONDS)
    resumed = 10.1 + 2 * MAX_TRACKING_GAP_SECONDS
    assert session.analyze([car(100)], resumed)["detections"][0]["id"] == 2


# --- session bookkeeping ---------------------------------------------------


def test_sessions_are_separate_and_removed_on_close():
    sessions = LiveSessions()
    sessions.open("a")
    sessions.open("b")
    assert sessions.get("a") is not sessions.get("b")
    sessions.close("a")
    assert sessions.get("a") is None
    assert len(sessions) == 1


def test_closing_an_unknown_session_is_harmless():
    LiveSessions().close("never-opened")
