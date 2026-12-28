import math

# Phase 3: time-to-contact (TTC) collision risk estimation.
#
# Proximity (perimeter.py) only answers "are these two objects close right now?".
# This module adds motion: given each object's Kalman-estimated velocity, is the
# gap between a close pair shrinking, and if so, how soon would they meet?
#
# LIMITATIONS (carried forward from perimeter.py, apply equally here):
#   - Image-space, not metric: distances and velocities are in pixels / sampled
#     frame, not real-world units. A closing speed of "10 px/frame" means
#     nothing physical without camera calibration and depth — TTC here is a
#     projection in image-space and sample-time, not true physical seconds.
#   - Linear constant-velocity projection: TTC assumes each object keeps moving
#     in a straight line at its current speed. Real objects accelerate and
#     turn, so this is a short-horizon first-order estimate, not a physics
#     simulation. Acceleration modeling, 3D depth, and camera calibration are
#     explicitly out of scope here (future work), not implemented.
# Closing pairs projected to meet sooner than this are flagged as risk.
TTC_RISK_SECONDS = 1.5


def compute_collision_risks(
    tracked: list[dict],
    velocities: dict[int, tuple[float, float]],
    proximity_pairs: list[dict],
    dt: float,
) -> list[dict]:
    """
    For each proximity pair (already known to be close), determine whether the
    two objects are closing and, if so, estimate time-to-contact.

    Inputs:
      tracked          — list of dicts with 'id' and 'bbox' ([x1,y1,x2,y2]), same
                          shape produced by IoUTracker.update().
      velocities       — {track_id: (vx, vy)} from IoUTracker.velocities(), in
                          pixels per sampled frame.
      proximity_pairs  — output of compute_proximity_pairs(); only pairs already
                          flagged close are considered (far pairs can't be a
                          collision risk regardless of how fast they're moving).
      dt               — seconds represented by one sampled frame (real video
                          time between processed frames), used only to express
                          TTC in seconds instead of raw sample-steps.

    Returns: one dict per pair that is BOTH closing and within TTC_RISK_SECONDS:
      id_a, id_b      — track ids (matches the corresponding proximity pair)
      closing_speed   — pixels/sampled-frame the gap is shrinking by (> 0)
      ttc             — projected seconds until contact at current motion
      risk            — always True for entries in this list

    Pairs that are separating or moving in parallel (closing_speed <= 0) are
    dropped entirely, as are closing pairs whose TTC is still comfortably far
    out — only genuine near-term risks are returned.
    """
    by_id = {t["id"]: t for t in tracked}
    risks = []

    for pair in proximity_pairs:
        a = by_id.get(pair["id_a"])
        b = by_id.get(pair["id_b"])
        if a is None or b is None:
            continue

        x1a, y1a, x2a, y2a = a["bbox"]
        x1b, y1b, x2b, y2b = b["bbox"]
        dx = (x1b + x2b) / 2.0 - (x1a + x2a) / 2.0
        dy = (y1b + y2b) / 2.0 - (y1a + y2a) / 2.0
        distance = math.sqrt(dx * dx + dy * dy)

        if distance < 1e-6:
            # Centers already coincide — treat as immediate contact.
            risks.append(
                {
                    "id_a": pair["id_a"],
                    "id_b": pair["id_b"],
                    "closing_speed": 0.0,
                    "ttc": 0.0,
                    "risk": True,
                }
            )
            continue

        vxa, vya = velocities.get(pair["id_a"], (0.0, 0.0))
        vxb, vyb = velocities.get(pair["id_b"], (0.0, 0.0))
        rel_vx = vxb - vxa
        rel_vy = vyb - vya

        # Closing speed = -(rate of change of distance) = the relative velocity
        # projected onto the line connecting the two centers. Positive means
        # the gap is shrinking; negative or zero means separating or the
        # relative motion is perpendicular to that line (e.g. parallel paths).
        closing_speed = -(dx * rel_vx + dy * rel_vy) / distance
        if closing_speed <= 0:
            continue

        ttc_frames = distance / closing_speed
        ttc_seconds = ttc_frames * dt

        if ttc_seconds < TTC_RISK_SECONDS:
            risks.append(
                {
                    "id_a": pair["id_a"],
                    "id_b": pair["id_b"],
                    "closing_speed": round(closing_speed, 3),
                    "ttc": round(ttc_seconds, 2),
                    "risk": True,
                }
            )

    return risks
