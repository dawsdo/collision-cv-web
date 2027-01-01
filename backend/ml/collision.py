"""
Time-to-contact (TTC): will two tracked boxes touch, and how soon?

Proximity (perimeter.py) only answers "are these two close right now?". This adds
motion. Both boxes are moved along at their Kalman-estimated velocities, and the
answer is the moment their edges first meet. Comparing edges instead of centers
matters twice: cars that pass in separate lanes get closer without ever meeting,
and large objects touch long before their centers do.

LIMITATIONS
  - Image space, not metric. Distances are pixels, so two boxes can meet in the
    picture while the objects are far apart in depth.
  - Straight lines at constant speed. Real objects brake and turn, so this is a
    short-horizon, first-order estimate, not a physics simulation.
  - Contact at the edge of the picture isn't predicted, because the boxes there show
    only part of an object. See _is_cut_off.
  - Boxes that already overlap are skipped. In a flat picture, overlap can mean
    contact, one object in front of the other, a rider on a bicycle, or the same
    vehicle detected as two classes, and there is nothing left to predict.
"""

import math

# Pairs projected to touch sooner than this are flagged as risk.
TTC_RISK_SECONDS = 1.5

# Slowest closing speed that counts, in pixels per tracker frame, on each axis where the
# boxes are still apart. Box edges wobble by a few pixels, and across a small gap that
# looks like imminent contact: without this floor, people standing side by side set off
# warnings.
MIN_CLOSING_SPEED = 15.0

# How far off an estimated speed can be, in pixels per tracker frame. Over the frames
# until contact that error adds up, so paths that only just meet may well miss. They
# count only if they would still meet with the boxes shrunk by that much, up to a
# share of the smaller box, so that a small object can still trigger a warning.
SPEED_ERROR = 7.0
MAX_SHRINK = 0.45

# Boxes this close to the edge of the picture count as cut off by it, in pixels. A
# smoothed box lags behind the detected one, so it can end just short of the edge.
EDGE_MARGIN = 10

# Boxes whose heights differ by more than this ratio are taken to be at different
# distances from the camera: a near car and a far one can cross in the picture while
# they are in separate lanes. Large buses and trucks are about twice as tall as the
# rest, so next to a person they get more room: a child can be in front of a truck.
MAX_HEIGHT_RATIO = 3.0
MAX_TRUCK_TO_PERSON_RATIO = 4.0
TALL_CLASSES = {"bus", "truck"}


def _is_cut_off(box: list, axis: int, frame_size: tuple[int, int]) -> bool:
    """
    True if the picture's edge cuts through `box` along `axis` (0 is x, 1 is y).

    Only the visible part of an object has a box. As a car drives out of the picture
    that part shrinks, so its center moves at half the car's speed, and whatever
    follows it at a steady distance seems to be catching up.
    """
    return box[axis] <= EDGE_MARGIN or box[axis + 2] >= frame_size[axis] - EDGE_MARGIN


def _is_different_distance(a: dict, b: dict) -> bool:
    """True if one object looks so much bigger that they can't be near each other."""

    def ratio(x: float, y: float) -> float:
        return max(x, y) / max(min(x, y), 1)

    height_a, height_b = (obj["bbox"][3] - obj["bbox"][1] for obj in (a, b))
    scale_a, scale_b = (2 if obj["class"] in TALL_CLASSES else 1 for obj in (a, b))
    seen = ratio(height_a, height_b)
    if scale_a != scale_b and "person" in (a["class"], b["class"]):
        return seen > MAX_TRUCK_TO_PERSON_RATIO
    # A far truck can look as tall as a near car, so compare at their real sizes too.
    # "Truck" also covers pickups, which are car-sized, so neither ratio is enough.
    return max(seen, ratio(height_a / scale_a, height_b / scale_b)) > MAX_HEIGHT_RATIO


def _first_contact(
    a: list, b: list, rel_v: tuple[float, float], shrink: float = 0.0
) -> tuple[float, int] | None:
    """
    When and how box `b`, moving at `rel_v` relative to box `a`, first touches it.

    Two boxes overlap when they overlap on x and on y at the same moment. Each axis
    gives the window of time in which that axis overlaps, so contact starts when the
    later window opens, unless the other has closed by then (a "swept AABB" test).
    Returns the frames until then and the axis on which they meet (0 is x, 1 is y),
    or None if they never touch, overlap already, or close too slowly to be sure.

    `shrink` asks for a deeper contact: the boxes must overlap by that many pixels.
    """
    start, end, meeting_axis = -math.inf, math.inf, 0
    for axis in (0, 1):
        a_lo, a_hi, b_lo, b_hi = a[axis], a[axis + 2], b[axis], b[axis + 2]
        margin = min(shrink, MAX_SHRINK * min(a_hi - a_lo, b_hi - b_lo))
        # This axis overlaps while b has shifted by more than `lo` and less than `hi`.
        lo, hi = a_lo - b_hi + margin, a_hi - b_lo - margin
        speed = rel_v[axis]
        if abs(speed) < MIN_CLOSING_SPEED and not lo < 0 < hi:
            return None  # apart on this axis, and not clearly getting closer
        if speed == 0:
            continue
        opens, closes = sorted((lo / speed, hi / speed))
        if opens > start:
            start, meeting_axis = opens, axis
        end = min(end, closes)
    return (start, meeting_axis) if 0 < start < end else None


def compute_collision_risks(
    tracked: list[dict],
    velocities: dict[int, tuple[float, float]],
    dt: float,
    frame_size: tuple[int, int],
) -> list[dict]:
    """
    Return the pairs of tracked objects that are on course to touch soon.

    Inputs:
      tracked     — dicts with 'id', 'class' and 'bbox' ([x1, y1, x2, y2]), as
                    returned by IoUTracker.update(). Every pair is checked, however
                    far apart: a fast object needs its warning while still distant.
      velocities  — {track_id: (vx, vy)} from IoUTracker.velocities(), in pixels
                    per tracker frame. Objects missing from it are skipped: their
                    speed isn't known yet, which is not the same as standing still.
      dt          — seconds in one tracker frame, to express TTC in seconds.
      frame_size  — (width, height) of the picture, to recognize boxes it cuts off.

    Returns one dict per pair:
      id_a, id_b      — track ids
      closing_speed   — pixels per frame at which the sides that will meet get closer
      ttc             — projected seconds until the boxes touch
      risk            — always True for entries in this list
    """
    risks = []
    known = [t for t in tracked if t["id"] in velocities]
    for i, a in enumerate(known):
        for b in known[i + 1 :]:
            vxa, vya = velocities[a["id"]]
            vxb, vyb = velocities[b["id"]]
            rel_v = (vxb - vxa, vyb - vya)

            box_a, box_b = a["bbox"], b["bbox"]

            contact = _first_contact(box_a, box_b, rel_v)
            if contact is None:
                continue
            frames, axis = contact
            if frames * dt >= TTC_RISK_SECONDS:
                continue
            if any(_is_cut_off(box, axis, frame_size) for box in (box_a, box_b)):
                continue
            if _is_different_distance(a, b):
                continue
            # The same test again, asking for the deeper contact.
            if _first_contact(box_a, box_b, rel_v, SPEED_ERROR * frames) is None:
                continue

            risks.append(
                {
                    "id_a": a["id"],
                    "id_b": b["id"],
                    "closing_speed": round(abs(rel_v[axis]), 3),
                    "ttc": round(frames * dt, 2),
                    "risk": True,
                }
            )
    return risks
