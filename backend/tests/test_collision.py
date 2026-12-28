import pytest

from ml.collision import TTC_RISK_SECONDS, compute_collision_risks
from ml.perimeter import compute_proximity_pairs
from ml.tracker import IoUTracker

PAIR = [{"id_a": 1, "id_b": 2}]


def obj(track_id, cx, cy, size=20):
    half = size / 2
    return {"id": track_id, "bbox": [cx - half, cy - half, cx + half, cy + half]}


def risks(velocity_a, velocity_b, distance=100, dt=1.0):
    tracked = [obj(1, 0, 0), obj(2, distance, 0)]
    return compute_collision_risks(tracked, {1: velocity_a, 2: velocity_b}, PAIR, dt)


def test_head_on_pair_reports_speed_and_time():
    # 100 px apart, closing at 60 + 40 px per frame, half a second per frame.
    assert risks((60, 0), (-40, 0), dt=0.5) == [
        {"id_a": 1, "id_b": 2, "closing_speed": 100.0, "ttc": 0.5, "risk": True}
    ]


def test_catching_up_from_behind_counts_as_closing():
    assert risks((120, 0), (20, 0))[0]["ttc"] == 1.0


@pytest.mark.parametrize(
    ("velocity_a", "velocity_b"),
    [
        ((-50, 0), (50, 0)),  # moving apart
        ((50, 0), (50, 0)),  # same speed, side by side
        ((0, 80), (0, 80)),  # parallel
        ((0, 80), (0, -80)),  # passing at right angles to the line between them
        ((0, 0), (0, 0)),  # parked
    ],
)
def test_pairs_that_are_not_closing_are_dropped(velocity_a, velocity_b):
    assert risks(velocity_a, velocity_b) == []


def test_only_motion_along_the_line_between_centers_counts():
    assert risks((100, 75), (0, 0))[0]["closing_speed"] == 100.0


def test_risk_threshold_is_exclusive():
    speed = 100 / TTC_RISK_SECONDS
    assert risks((speed, 0), (0, 0)) == []
    assert len(risks((speed + 1, 0), (0, 0))) == 1


def test_matching_centers_count_as_contact_now():
    result = risks((0, 0), (0, 0), distance=0)
    assert result[0]["ttc"] == 0.0
    assert result[0]["closing_speed"] == 0.0


def test_pair_with_an_unknown_track_is_skipped():
    assert compute_collision_risks([obj(1, 0, 0)], {}, PAIR, 1.0) == []


def test_missing_velocity_is_treated_as_still():
    tracked = [obj(1, 0, 0), obj(2, 100, 0)]
    result = compute_collision_risks(tracked, {1: (100, 0)}, PAIR, 1.0)
    assert result[0]["closing_speed"] == 100.0


def run_pipeline(positions, dt):
    """Feed (cx_a, cx_b) centers through tracker, proximity and risk."""
    tracker = IoUTracker()
    latest = []
    for cx_a, cx_b in positions:
        detections = [
            {"class": "car", "confidence": 0.9, "bbox": obj(0, cx, 100, 60)["bbox"]}
            for cx in (cx_a, cx_b)
        ]
        tracked = tracker.update(detections)
        pairs = compute_proximity_pairs(tracked)
        latest = compute_collision_risks(tracked, tracker.velocities(), pairs, dt)
    return latest


def test_pipeline_flags_two_cars_driving_at_each_other():
    result = run_pipeline([(100 + 20 * i, 500 - 20 * i) for i in range(7)], 1 / 3)
    # True values: 160 px apart, closing at 40 px per frame, 3 frames a second.
    assert result[0]["ttc"] == pytest.approx(160 / 40 / 3, abs=0.1)


def test_pipeline_ignores_two_parked_cars():
    assert run_pipeline([(100, 180)] * 10, 1 / 3) == []


def test_pipeline_ignores_cars_driving_side_by_side():
    assert run_pipeline([(100 + 20 * i, 200 + 20 * i) for i in range(10)], 1 / 3) == []
