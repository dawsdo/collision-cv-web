import itertools
import math
import random

import pytest

from ml.live import MIN_FRAME_INTERVAL, LiveSession, LiveSessions
from ml.tracker import MAX_TRACKING_GAP_SECONDS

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

FRAME = (1920, 1080)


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
        result = session.analyze([car(path(now)) for path in paths], 500.0 + now, FRAME)
    return result, now


FRAME_GAPS = {
    "10 fps": [0.1] * 14,
    "5 fps": [0.2] * 7,
    "3 fps, as in uploaded video": [1 / 3] * 5,
    "uneven": [0.1, 0.3, 0.1, 0.2, 0.4, 0.1, 0.2],
}


@pytest.mark.parametrize("gaps", FRAME_GAPS.values(), ids=FRAME_GAPS.keys())
def test_time_to_contact_is_in_real_seconds_at_any_frame_rate(gaps):
    # Two 60 px cars, each moving at 60 px a second, that touch at 2.25 seconds.
    result, now = drive(
        LiveSession(), gaps, lambda t: 100 + 60 * t, lambda t: 430 - 60 * t
    )
    assert result["collisions"][0]["ttc"] == pytest.approx(2.25 - now, abs=0.15)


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


def all_warnings(objects, sigma=0.0, frames=60, seed=7):
    """
    Every warning in a 10 fps session. Each object is (x, y, vx, width, height), in
    pixels and pixels a second. `sigma` is how much each box edge wobbles.
    """
    rng, session, found = random.Random(seed), LiveSession(), []
    for i in range(frames):
        now, detections = i * 0.1, []
        for x, y, vx, w, h in objects:
            cx = x + vx * now
            box = [cx - w / 2, y - h / 2, cx + w / 2, y + h / 2]
            box = [round(edge + rng.gauss(0, sigma)) for edge in box]
            detections.append({"class": "car", "confidence": 0.9, "bbox": box})
        for risk in session.analyze(detections, now, FRAME)["collisions"]:
            found.append((now, risk["ttc"]))
    return found


@pytest.mark.parametrize("sigma", [0, 2])
@pytest.mark.parametrize("lane_gap", [20, 40, 80])
def test_cars_passing_in_separate_lanes_get_no_warning(lane_gap, sigma):
    cars = [(100, 200, 120, 90, 45), (900, 245 + lane_gap, -120, 90, 45)]
    assert all_warnings(cars, sigma) == []


@pytest.mark.parametrize("width", [60, 150, 300])
def test_large_objects_get_their_warning_before_they_touch(width):
    # Edges start 480 px apart and close at 120 px a second: contact at 4 s.
    cars = [(500, 200, 60, width, 60), (980 + width, 200, -60, width, 60)]
    first_at, ttc = all_warnings(cars)[0]
    assert 4 - first_at > 1.3
    assert ttc == pytest.approx(4 - first_at, abs=0.1)


@pytest.mark.parametrize("gap", [20, 40, 80])
@pytest.mark.parametrize("speed", [150, 300, 450, -300])
def test_cars_that_drive_out_of_the_picture_get_no_warning(speed, gap):
    # One lane, one speed. Only the visible part of the leading car has a box.
    session, seen_cut_off = LiveSession(), False
    for i in range(60):
        detections = []
        for lead in (0, 150 + gap):
            cx = 1100 + speed * i * 0.1 - math.copysign(lead, speed)
            left, right = max(0, cx - 75), min(FRAME[0], cx + 75)
            if right - left > 60:
                seen_cut_off |= right - left < 150
                box = [round(left), 260, round(right), 340]
                detections.append({"class": "car", "confidence": 0.9, "bbox": box})
        assert session.analyze(detections, i * 0.1, FRAME)["collisions"] == []
    assert seen_cut_off


def test_still_objects_a_few_pixels_apart_get_no_warning():
    # Contact would be close if either really moved, so only jitter can trip this.
    people = [(300 + 55 * i, 300, 0, 45, 130) for i in range(3)]
    for seed in range(5):
        assert all_warnings(people, sigma=4, frames=300, seed=seed) == []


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
            warned += bool(session.analyze(boxes, i * 0.1, FRAME)["collisions"])
    assert warned <= 2


def test_ids_hold_across_uneven_frames():
    session, seen = LiveSession(), set()
    for now in itertools.accumulate(FRAME_GAPS["uneven"] * 3):
        result = session.analyze([car(100 + 90 * now)], now, FRAME)
        seen.add(result["detections"][0]["id"])
    assert seen == {1}


def test_a_long_pause_starts_tracking_over():
    session = LiveSession()
    session.analyze([car(100)], 10.0, FRAME)
    session.analyze([car(100)], 10.0 + MAX_TRACKING_GAP_SECONDS, FRAME)
    resumed = 10.1 + 2 * MAX_TRACKING_GAP_SECONDS
    assert session.analyze([car(100)], resumed, FRAME)["detections"][0]["id"] == 2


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
