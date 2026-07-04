# Architecture

How Collision CV Web turns raw object detections into collision-risk estimates. The pipeline runs in stages, each building on the last.

## Pipeline

```
detect (YOLOv8) → track (IoU) → predict (Kalman) → proximity → collision risk (TTC)
```

Detection runs on three input paths (image upload, video upload, live webcam). The tracking-and-collision stages currently run on the video-upload path.

## Stages

### 1. Detection
YOLOv8 (`yolov8s`) runs inference per frame, returning bounding boxes for vehicles and people (person, bicycle, car, motorcycle, bus, truck). Confidence threshold 0.4.

### 2. Tracking — IoU matching
Detection has no memory: the same object in consecutive frames is just two unrelated boxes. To assign persistent IDs, each new detection is matched to existing tracks by **Intersection-over-Union** (overlap area ÷ union area of two boxes). An object barely moves between frames, so its box overlaps heavily with its previous position. Greedy highest-overlap matching links them; the match threshold is 0.3. Unmatched detections spawn new track IDs; tracks unseen for more than 30 frames are retired.

### 3. Motion prediction — Kalman filter
IoU matching alone fails when an object moves fast or is briefly occluded (its boxes stop overlapping, so it gets a new ID). Each track carries a Kalman filter with state `[cx, cy, w, h, vx, vy]` (center, size, velocity):

- **Predict:** advance position by velocity each frame *before* matching, so fast or briefly-hidden objects still match, and a track can "coast" through a short occlusion.
- **Correct:** when a detection matches, blend the prediction with the measured box via the Kalman gain — trusting the measurement more when the prediction is uncertain (e.g. just after a gap), and the prediction more when detections are noisy.

Velocity is never directly measured; the filter infers it from how position changes over time. This is a from-scratch SORT-style tracker. The velocity it produces is what makes collision estimation possible.

### 4. Proximity
With stable IDs and positions, every pair of tracked objects is checked each frame for closeness, using both center-to-center distance and the gap between nearest box edges.

### 5. Collision risk — time-to-contact
Proximity alone is noisy (two parked cars are close but not a risk). This stage uses tracked velocities to compute **closing speed**: the relative velocity of a pair projected onto the line between their centers. Objects moving in parallel contribute zero closing speed and are ignored; only pairs actually approaching are considered. For those, **time-to-contact** (distance ÷ closing speed) estimates urgency, and pairs below a risk threshold (~1.5s) are flagged.

The result distinguishes "these two are near each other" from "these two are near each other *and closing fast*" — proximity vs. an actual collision risk.

## Limitations

**Image space, not real-world distance.** All proximity and time-to-contact math is in pixels. Perspective means two objects that look close in the image may be far apart in reality. True metric distance would require camera calibration or depth estimation.

**Linear motion projection.** The collision estimate assumes constant-velocity, straight-line motion. Real vehicles accelerate and turn, so this is a first-order estimate valid over short time horizons, not a physics simulation.

## Stack

**Backend:** Python, Flask, Flask-SocketIO, ultralytics (YOLOv8), OpenCV, NumPy. The tracker, proximity, and collision logic are hand-written, not library black boxes.

**Frontend:** React 19, Vite, TypeScript. SVG overlays render bounding boxes, track IDs, proximity links, and collision-risk indicators. The live-webcam path uses Socket.IO with skip-if-busy backpressure to bound latency.
