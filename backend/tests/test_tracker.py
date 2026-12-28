import numpy as np
import pytest

from ml.tracker import (
    IOU_THRESHOLD,
    MAX_FRAMES_MISSING,
    IoUTracker,
    KalmanBox,
    compute_iou,
)


def det(x1, y1, x2, y2, cls="car"):
    return {"class": cls, "confidence": 0.9, "bbox": [x1, y1, x2, y2]}


def box_at(cx, cy, size=40, cls="car"):
    half = size // 2
    return det(cx - half, cy - half, cx + half, cy + half, cls)


# --- compute_iou -----------------------------------------------------------


def test_iou_identical_boxes_is_one():
    assert compute_iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0


def test_iou_partial_overlap():
    # 5x5 overlap, union 100 + 100 - 25.
    assert compute_iou([0, 0, 10, 10], [5, 5, 15, 15]) == pytest.approx(25 / 175)


def test_iou_contained_box_is_area_ratio():
    assert compute_iou([0, 0, 10, 10], [0, 0, 5, 5]) == pytest.approx(0.25)


@pytest.mark.parametrize(
    "other",
    [
        [20, 20, 30, 30],  # apart
        [10, 0, 20, 10],  # share an edge
        [10, 10, 20, 20],  # share a corner
        [5, 5, 5, 5],  # zero area
    ],
)
def test_iou_without_overlap_is_zero(other):
    assert compute_iou([0, 0, 10, 10], other) == 0.0


def test_iou_is_symmetric():
    a, b = [0, 0, 30, 10], [10, 5, 40, 25]
    assert compute_iou(a, b) == compute_iou(b, a)


# --- KalmanBox -------------------------------------------------------------


def test_kalman_starts_still_at_the_first_box():
    kf = KalmanBox([10, 20, 50, 80])
    assert kf.to_bbox() == [10, 20, 50, 80]
    assert kf.x[4:].tolist() == [0.0, 0.0]


def test_kalman_learns_constant_velocity():
    kf = KalmanBox([0, 100, 40, 140])
    for step in range(1, 16):
        kf.predict()
        kf.correct([8 * step, 100 - 3 * step, 40 + 8 * step, 140 - 3 * step])
    assert kf.x[4] == pytest.approx(8, abs=0.2)
    assert kf.x[5] == pytest.approx(-3, abs=0.2)


def test_kalman_predict_grows_uncertainty_and_correct_shrinks_it():
    kf = KalmanBox([0, 0, 40, 40])
    start = np.trace(kf.P)
    kf.predict()
    predicted = np.trace(kf.P)
    kf.correct([0, 0, 40, 40])
    assert predicted > start
    assert np.trace(kf.P) < predicted


# --- IoUTracker ------------------------------------------------------------


def test_ids_are_stable_while_an_object_moves():
    tracker = IoUTracker()
    ids = {tracker.update([box_at(50 + 6 * i, 100)])[0]["id"] for i in range(20)}
    assert ids == {1}


def test_each_new_object_gets_its_own_id():
    out = IoUTracker().update([box_at(50, 50), box_at(300, 50), box_at(50, 300)])
    assert [d["id"] for d in out] == [1, 2, 3]


def test_output_keeps_detection_order_and_fields():
    tracker = IoUTracker()
    tracker.update([box_at(50, 50), box_at(300, 50, cls="bus")])
    out = tracker.update([box_at(300, 50, cls="bus"), box_at(50, 50)])
    assert [(d["id"], d["class"]) for d in out] == [(2, "bus"), (1, "car")]
    assert all(d["confidence"] == 0.9 for d in out)


def test_greedy_matching_gives_a_detection_to_its_best_track():
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 100), det(40, 0, 140, 100)])
    # Both tracks clear the threshold for this box, and track 2 overlaps it more.
    candidate = det(30, 0, 130, 100)
    assert compute_iou([0, 0, 100, 100], candidate["bbox"]) > IOU_THRESHOLD
    out = tracker.update([candidate])
    assert out[0]["id"] == 2


def test_greedy_matching_never_assigns_one_track_twice():
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 100)])
    out = tracker.update([det(10, 0, 110, 100), det(2, 0, 102, 100)])
    # The closer box keeps the track; the other starts a new one.
    assert [d["id"] for d in out] == [2, 1]


def test_low_overlap_starts_a_new_track():
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 100)])
    out = tracker.update([det(80, 0, 180, 100)])
    assert out[0]["id"] == 2


def test_track_coasts_through_a_short_gap():
    tracker = IoUTracker()
    for i in range(8):
        tracker.update([box_at(50 + 15 * i, 100)])
    for _ in range(4):
        assert tracker.update([]) == []
    last_seen, reappears = box_at(50 + 15 * 7, 100), box_at(50 + 15 * 12, 100)
    # Without motion prediction these boxes don't overlap at all.
    assert compute_iou(last_seen["bbox"], reappears["bbox"]) == 0.0
    assert tracker.update([reappears])[0]["id"] == 1


def test_track_survives_up_to_the_missing_limit():
    tracker = IoUTracker()
    tracker.update([box_at(100, 100)])
    for _ in range(MAX_FRAMES_MISSING):
        tracker.update([])
    assert tracker.update([box_at(100, 100)])[0]["id"] == 1


def test_track_is_retired_past_the_limit_and_its_id_is_not_reused():
    tracker = IoUTracker()
    tracker.update([box_at(100, 100)])
    for _ in range(MAX_FRAMES_MISSING + 1):
        tracker.update([])
    assert tracker.velocities() == {}
    assert tracker.update([box_at(100, 100)])[0]["id"] == 2


def test_velocities_cover_every_active_track():
    tracker = IoUTracker()
    for i in range(15):
        tracker.update([box_at(50 + 5 * i, 100), box_at(400, 300 - 4 * i)])
    velocities = tracker.velocities()
    assert velocities[1] == pytest.approx((5, 0), abs=0.3)
    assert velocities[2] == pytest.approx((0, -4), abs=0.3)
