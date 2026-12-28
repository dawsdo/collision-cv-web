import pytest

from ml.perimeter import (
    PROXIMITY_DISTANCE_PX,
    PROXIMITY_GAP_PX,
    _box_gap,
    compute_proximity_pairs,
)


def obj(track_id, x1, y1, x2, y2):
    return {"id": track_id, "class": "car", "bbox": [x1, y1, x2, y2]}


@pytest.mark.parametrize(
    ("other", "gap"),
    [
        ([25, 0, 35, 10], 15),  # beside
        ([0, 30, 10, 40], 20),  # below
        ([13, 14, 20, 20], 5),  # diagonal, a 3-4-5 triangle
        ([10, 0, 20, 10], 0),  # touching
        ([5, 5, 15, 15], 0),  # overlapping
    ],
)
def test_box_gap(other, gap):
    assert _box_gap([0, 0, 10, 10], other) == pytest.approx(gap)
    assert _box_gap(other, [0, 0, 10, 10]) == pytest.approx(gap)


def test_no_pairs_without_two_objects():
    assert compute_proximity_pairs([]) == []
    assert compute_proximity_pairs([obj(1, 0, 0, 10, 10)]) == []


def test_close_centers_are_flagged():
    pairs = compute_proximity_pairs([obj(1, 0, 0, 20, 20), obj(2, 100, 0, 120, 20)])
    assert pairs == [
        {
            "id_a": 1,
            "id_b": 2,
            "center_distance": 100.0,
            "box_gap": 80.0,
            "is_close": True,
        }
    ]


def test_wide_boxes_are_flagged_by_their_edges():
    # Centers are 410 px apart, well past the center threshold.
    trucks = [obj(1, 0, 0, 400, 100), obj(2, 410, 0, 810, 100)]
    pairs = compute_proximity_pairs(trucks)
    assert pairs[0]["box_gap"] == 10.0
    assert pairs[0]["center_distance"] > PROXIMITY_DISTANCE_PX


def test_thresholds_are_exclusive():
    size = 20
    at_center_limit = [
        obj(1, 0, 0, size, size),
        obj(2, PROXIMITY_DISTANCE_PX, 0, PROXIMITY_DISTANCE_PX + size, size),
    ]
    at_gap_limit = [
        obj(1, 0, 0, 400, 100),
        obj(2, 400 + PROXIMITY_GAP_PX, 0, 800 + PROXIMITY_GAP_PX, 100),
    ]
    assert compute_proximity_pairs(at_center_limit) == []
    assert compute_proximity_pairs(at_gap_limit) == []


def test_every_close_pair_is_reported_once():
    row = [obj(i, i * 50, 0, i * 50 + 20, 20) for i in range(1, 5)]
    pairs = {(p["id_a"], p["id_b"]) for p in compute_proximity_pairs(row)}
    assert pairs == {(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)}
