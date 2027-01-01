import pytest

from ml.collision import MIN_CLOSING_SPEED, TTC_RISK_SECONDS, compute_collision_risks
from ml.tracker import IoUTracker


FRAME = (4000, 4000)


def obj(track_id, cx, cy, width=20, height=20):
    """A box centered `cx` and `cy` pixels away from the middle of the picture."""
    cx, cy = cx + FRAME[0] / 2, cy + FRAME[1] / 2
    return {
        "id": track_id,
        "class": "car",
        "bbox": [cx - width / 2, cy - height / 2, cx + width / 2, cy + height / 2],
    }


def risks(velocity_a, velocity_b, b=None, dt=1.0):
    """Object 1 is 20 px square at (0, 0). Object 2 defaults to 100 px clear of it."""
    tracked = [obj(1, 0, 0), b or obj(2, 120, 0)]
    return compute_collision_risks(tracked, {1: velocity_a, 2: velocity_b}, dt, FRAME)


def test_head_on_pair_reports_speed_and_time():
    # Edges 100 px apart, closing at 60 + 40 px per frame, half a second per frame.
    assert risks((60, 0), (-40, 0), dt=0.5) == [
        {"id_a": 1, "id_b": 2, "closing_speed": 100.0, "ttc": 0.5, "risk": True}
    ]


def test_catching_up_from_behind_counts_as_closing():
    assert risks((120, 0), (20, 0))[0]["ttc"] == 1.0


@pytest.mark.parametrize(
    ("velocity_a", "velocity_b"),
    [
        ((-50, 0), (50, 0)),  # moving apart
        ((50, 0), (50, 0)),  # same speed, one behind the other
        ((0, 80), (0, 80)),  # parallel
        ((0, 80), (0, -80)),  # passing at right angles to the line between them
        ((0, 0), (0, 0)),  # parked
    ],
)
def test_pairs_that_are_not_closing_are_dropped(velocity_a, velocity_b):
    assert risks(velocity_a, velocity_b) == []


@pytest.mark.parametrize("offset", [25, 60, 150])
def test_passing_in_separate_lanes_is_not_a_risk(offset):
    # The centers get closer at 100 px a frame, but the boxes never meet.
    assert risks((50, 0), (-50, 0), obj(2, 120, offset)) == []


def test_a_path_that_only_grazes_is_not_a_risk():
    # 1 px of overlap on a 20 px box, well inside the error of a real velocity.
    assert risks((50, 0), (-50, 0), obj(2, 120, 19)) == []
    assert len(risks((50, 0), (-50, 0), obj(2, 120, 10))) == 1


def test_a_shallow_contact_counts_once_it_is_near():
    # The paths overlap by 5 px. Speed error matters less the sooner they meet.
    assert risks((50, 0), (-50, 0), obj(2, 120, 15)) == []
    assert len(risks((50, 0), (-50, 0), obj(2, 70, 15))) == 1


def test_crossing_paths_count_only_if_both_arrive_together():
    from_below = obj(2, 100, 100)
    assert risks((100, 0), (0, -100), from_below)[0]["ttc"] == pytest.approx(0.8)
    # The second object is far slower, so the first is gone before it arrives.
    assert risks((100, 0), (0, -30), from_below) == []


@pytest.mark.parametrize("width", [20, 200, 600])
def test_time_is_measured_to_the_edges_at_any_size(width):
    tracked = [obj(1, 0, 0, width), obj(2, width + 100, 0, width)]
    result = compute_collision_risks(tracked, {1: (100, 0), 2: (0, 0)}, 1.0, FRAME)
    assert result[0]["ttc"] == 1.0


def test_distance_alone_does_not_hide_a_fast_pair():
    assert risks((800, 0), (0, 0), obj(2, 820, 0))[0]["ttc"] == 1.0


def test_risk_threshold_is_exclusive():
    speed = 100 / TTC_RISK_SECONDS
    assert risks((speed, 0), (0, 0)) == []
    assert len(risks((speed + 1, 0), (0, 0))) == 1


def test_closing_slower_than_box_jitter_is_ignored():
    near = obj(2, 25, 0)  # a 5 px gap
    assert risks((MIN_CLOSING_SPEED - 1, 0), (0, 0), near) == []
    assert len(risks((MIN_CLOSING_SPEED + 1, 0), (0, 0), near)) == 1


@pytest.mark.parametrize("offset", [0, 5, 15])
def test_boxes_that_already_overlap_are_skipped(offset):
    # A rider on a bicycle, or one truck detected as both a car and a truck.
    assert risks((50, 0), (0, 0), obj(2, offset, 0)) == []


def at(x1, y1, x2, y2):
    return {"id": 1, "class": "car", "bbox": [x1, y1, x2, y2]}


def test_contact_across_the_edge_that_cuts_a_box_off_is_not_predicted():
    # The front car is leaving on the right, so its box shrinks and seems to slow.
    behind = {"id": 2, "class": "car", "bbox": [3700, 1000, 3850, 1080]}
    velocities = {1: (40, 0), 2: (100, 0)}
    leaving, whole = at(3900, 1000, 4000, 1080), at(3890, 1000, 3980, 1080)
    assert compute_collision_risks([leaving, behind], velocities, 1.0, FRAME) == []
    assert len(compute_collision_risks([whole, behind], velocities, 1.0, FRAME)) == 1


def test_a_box_cut_off_below_can_still_be_hit_from_the_side():
    # Two people close to a webcam, legs out of the picture, walk into each other.
    people = [
        at(1000, 3600, 1100, 4000),
        {"id": 2, "class": "car", "bbox": [1200, 3600, 1300, 4000]},
    ]
    velocities = {1: (50, 0), 2: (-50, 0)}
    assert len(compute_collision_risks(people, velocities, 1.0, FRAME)) == 1


def test_objects_at_different_distances_are_skipped():
    # A near car drives away while a far one approaches in the other lane.
    boxes = [
        at(458, 369, 579, 470),
        {"id": 2, "class": "car", "bbox": [658, 250, 694, 281]},
    ]
    velocities = {1: (25, -25), 2: (-20, 5)}
    assert compute_collision_risks(boxes, velocities, 1 / 3, FRAME) == []


@pytest.mark.parametrize(
    ("class_a", "height_a", "class_b", "height_b", "warned"),
    [
        ("truck", 300, "person", 80, 1),  # a child in front of a truck
        ("car", 300, "person", 80, 0),  # a car this size is much nearer
        ("truck", 300, "car", 80, 0),  # a near truck and a far car
        ("car", 200, "truck", 100, 0),  # a near car and a far truck
        ("car", 200, "car", 100, 1),
    ],
)
def test_size_tells_whether_two_objects_can_be_close(
    class_a, height_a, class_b, height_b, warned
):
    boxes = [
        {"id": 1, "class": class_a, "bbox": [1000, 1300 - height_a, 1500, 1300]},
        {"id": 2, "class": class_b, "bbox": [1600, 1300 - height_b, 1650, 1300]},
    ]
    velocities = {1: (70, 0), 2: (0, 0)}
    assert len(compute_collision_risks(boxes, velocities, 1 / 3, FRAME)) == warned


def test_people_walking_in_separate_rows_get_no_warning():
    # They close fast sideways, but the gap between the rows only shrinks by jitter.
    walker, other = obj(1, 0, 0, 40, 120), obj(2, 270, 143, 40, 120)
    velocities = {1: (57, 12), 2: (0, 0)}
    assert compute_collision_risks([walker, other], velocities, 1 / 3, FRAME) == []


def test_sideways_speed_does_not_make_jitter_look_like_closing():
    # A long vehicle in the next lane, 8 px away. That gap closes at 6 px a frame,
    # which is jitter, while the two drive past each other at 60.
    assert risks((60, 6), (0, 0), obj(2, 130, 28, width=200)) == []


def test_an_object_with_unknown_speed_is_skipped():
    tracked = [obj(1, 0, 0), obj(2, 120, 0)]
    assert compute_collision_risks(tracked, {1: (100, 0)}, 1.0, FRAME) == []
    assert (
        len(compute_collision_risks(tracked, {1: (100, 0), 2: (0, 0)}, 1.0, FRAME)) == 1
    )


def run_pipeline(positions, dt, width=60):
    """Feed (cx_a, cx_b) centers through the tracker and the risk step."""
    tracker = IoUTracker()
    latest = []
    for cx_a, cx_b in positions:
        detections = [
            {
                "class": "car",
                "confidence": 0.9,
                "bbox": obj(0, cx, 100, width, 60)["bbox"],
            }
            for cx in (cx_a, cx_b)
        ]
        tracked = tracker.update(detections)
        latest = compute_collision_risks(tracked, tracker.velocities(), dt, FRAME)
    return latest


def test_pipeline_flags_two_cars_driving_at_each_other():
    result = run_pipeline([(100 + 20 * i, 500 - 20 * i) for i in range(7)], 1 / 3)
    # True values: edges 100 px apart, closing at 40 px per frame, 3 frames a second.
    assert result[0]["ttc"] == pytest.approx(100 / 40 / 3, abs=0.1)


@pytest.mark.parametrize("speed", [60, 90, 130])
def test_pipeline_flags_cars_too_fast_to_overlap_themselves(speed):
    # 100 px wide cars that move 0.6 to 1.3 of their width between samples, with
    # edges 9 steps apart at first: after 3 steps each, 1.5 frames from contact.
    path = [(speed * i, 100 + 9 * speed - speed * i) for i in range(4)]
    result = run_pipeline(path, 1 / 3, width=100)
    assert result[0]["ttc"] == pytest.approx(0.5, abs=0.05)


def test_pipeline_ignores_two_parked_cars():
    assert run_pipeline([(100, 180)] * 10, 1 / 3) == []


def test_pipeline_ignores_cars_driving_side_by_side():
    assert run_pipeline([(100 + 20 * i, 200 + 20 * i) for i in range(10)], 1 / 3) == []


def test_a_car_that_was_just_noticed_does_not_alarm_the_one_behind():
    # Same lane, same speed, 200 px apart. The front car is only detected from the
    # second frame, and must not pass for a standing one until its speed is known.
    tracker = IoUTracker()
    for i in range(5):
        cars = [obj(0, 60 * i, 100, 100, 60)]
        if i > 0:
            cars.append(obj(0, 60 * i + 200, 100, 100, 60))
        detections = [
            {"class": "car", "confidence": 0.9, "bbox": c["bbox"]} for c in cars
        ]
        tracked = tracker.update(detections)
        assert (
            compute_collision_risks(tracked, tracker.velocities(), 1 / 3, FRAME) == []
        )


def test_parked_cars_that_are_detected_in_turns_get_no_warning():
    # A different car of the row is found each time, as if one car were moving.
    tracker = IoUTracker()
    for x in (490, 360, 230):
        detections = [
            {"class": "car", "confidence": 0.9, "bbox": [left, 300, left + 100, 380]}
            for left in (100, x)
        ]
        tracked = tracker.update(detections)
        assert (
            compute_collision_risks(tracked, tracker.velocities(), 1 / 3, FRAME) == []
        )
