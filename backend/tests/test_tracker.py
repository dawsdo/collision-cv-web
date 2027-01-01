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


def test_kalman_split_steps_move_as_far_as_one_whole_step():
    whole, split = KalmanBox([0, 0, 40, 40]), KalmanBox([0, 0, 40, 40])
    whole.x[4] = split.x[4] = 30.0
    whole.predict()
    for _ in range(4):
        split.predict(0.25)
    assert split.x[0] == pytest.approx(whole.x[0])


def test_kalman_noise_adds_up_with_elapsed_time():
    kf = KalmanBox([0, 0, 40, 40])
    kf.P[:] = 0  # so that only the added noise shows
    for _ in range(4):
        kf.predict(0.25)
    # Four quarter steps add one whole step's noise to size and velocity.
    assert np.diag(kf.P)[2:] == pytest.approx(np.diag(KalmanBox.Q)[2:])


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
    tracker.update([det(0, 0, 100, 100)])
    out = tracker.update([det(80, 0, 180, 100)])
    assert out[0]["id"] == 2


@pytest.mark.parametrize("step", [60, 100, 140])
def test_fast_objects_keep_their_id(step):
    # 100 px wide, so from one frame to the next the boxes barely overlap or don't.
    tracker = IoUTracker()
    boxes = [det(step * i, 0, step * i + 100, 60) for i in range(8)]
    assert {tracker.update([box])[0]["id"] for box in boxes} == {1}
    assert tracker.velocities()[1][0] == pytest.approx(step, abs=2)


def test_reach_shrinks_with_the_time_between_frames():
    # 100 px in a third of a frame is 300 px a frame: too fast to be the same object.
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 60)])
    assert tracker.update([det(100, 0, 200, 60)], dt=1 / 3)[0]["id"] == 2


@pytest.mark.parametrize(
    "other",
    [
        det(200, 0, 300, 60),  # too far
        det(100, 0, 200, 60, cls="person"),  # another class
        det(100, 0, 300, 60),  # twice as wide
        det(0, 100, 100, 160),  # more than 1.5 heights below
    ],
)
def test_a_different_object_nearby_does_not_take_over_a_new_track(other):
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 60)])
    assert tracker.update([other])[0]["id"] == 2


def test_only_new_tracks_match_by_distance():
    # A parked car leaves the picture as another one shows up a car length away.
    tracker = IoUTracker()
    for _ in range(3):
        tracker.update([det(0, 0, 100, 60)])
    assert tracker.update([det(120, 0, 220, 60)])[0]["id"] == 2


def test_overlap_beats_distance():
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 60)])
    out = tracker.update([det(105, 0, 205, 60), det(30, 0, 130, 60)])
    assert [d["id"] for d in out] == [2, 1]


def test_speed_is_reported_once_it_is_confirmed():
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 60)])
    assert tracker.velocities() == {}  # seen once
    tracker.update([det(100, 0, 200, 60)])
    assert tracker.velocities() == {}  # matched by distance, a good guess
    tracker.update([det(200, 0, 300, 60)])
    assert tracker.velocities() == {}  # where expected, but that can be a coincidence
    tracker.update([det(300, 0, 400, 60)])
    assert tracker.velocities()[1][0] == pytest.approx(100, abs=2)


def test_speed_from_sightings_close_together_is_not_reported():
    # Two samples half a frame apart: 5 px of jitter would pass for 10 px a frame.
    tracker = IoUTracker()
    tracker.update([det(0, 0, 100, 60)])
    tracker.update([det(5, 0, 105, 60)], 0.5)
    assert tracker.velocities() == {}
    tracker.update([det(0, 0, 100, 60)])
    assert list(tracker.velocities()) == [1]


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
    assert tracker._tracks == []
    assert tracker.update([box_at(100, 100)])[0]["id"] == 2


def test_velocities_cover_every_active_track():
    tracker = IoUTracker()
    for i in range(15):
        tracker.update([box_at(50 + 5 * i, 100), box_at(400, 300 - 4 * i)])
    velocities = tracker.velocities()
    assert velocities[1] == pytest.approx((5, 0), abs=0.3)
    assert velocities[2] == pytest.approx((0, -4), abs=0.3)


def test_uneven_frame_times_do_not_distort_velocity():
    # 24 px per frame of real motion, seen at uneven moments.
    tracker, position = IoUTracker(), 50.0
    tracker.update([box_at(50, 100)])
    for dt in [0.3, 0.6, 0.3, 0.9, 0.4, 0.3, 0.7, 0.5] * 3:
        position += 24 * dt
        tracker.update([box_at(round(position), 100)], dt)
    assert list(tracker.velocities()) == [1]
    assert tracker.velocities()[1][0] == pytest.approx(24, abs=1.5)


def test_missing_limit_counts_elapsed_frames_not_updates():
    tracker = IoUTracker()
    tracker.update([box_at(100, 100)])
    for _ in range(MAX_FRAMES_MISSING + 5):
        tracker.update([], dt=0.5)
    assert [track.id for track in tracker._tracks] == [1]
    for _ in range(MAX_FRAMES_MISSING):
        tracker.update([], dt=0.5)
    assert tracker._tracks == []


def test_clear_forgets_tracks_but_not_used_ids():
    tracker = IoUTracker()
    tracker.update([box_at(100, 100)])
    tracker.clear()
    assert tracker._tracks == []
    assert tracker.update([box_at(100, 100)])[0]["id"] == 2
