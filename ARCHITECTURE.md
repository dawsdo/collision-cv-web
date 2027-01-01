# Architecture

How Collision CV Web turns raw object detections into collision-risk estimates. The pipeline runs in stages, each building on the last.

## Pipeline

```
detect (YOLOv8) → track (IoU) → predict (Kalman) → proximity → collision risk (TTC)
```

Detection runs on three input paths (image upload, video upload, live webcam). The tracking and collision stages run on the two that have motion: video upload and live webcam. Both call the same tracker, proximity and risk code; see [Live mode](#live-mode) for what differs.

## Stages

### 1. Detection
YOLOv8 (`yolov8s`) runs inference per frame, returning bounding boxes for vehicles and people (person, bicycle, car, motorcycle, bus, truck). Confidence threshold 0.4.

### 2. Tracking — IoU matching
Detection has no memory: the same object in consecutive frames is just two unrelated boxes. To assign persistent IDs, each new detection is matched to existing tracks by **Intersection-over-Union** (overlap area ÷ union area of two boxes). An object barely moves between frames, so its box overlaps heavily with its previous position. Greedy highest-overlap matching links them; the match threshold is 0.3. Unmatched detections spawn new track IDs; tracks unseen for more than 30 frames are retired. A frame here is a third of a second, the video sampling step, so that is about 10 seconds.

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

## Live mode

Uploaded video is sampled at a fixed step, so the tracker can treat "one frame" as its unit of time. Live frames can't work that way: the client skips frames while one is being processed, so the time between them changes with the speed of the machine. Treating each as one frame would make every velocity, and every time-to-contact, wrong.

So the live path (`backend/ml/live.py`) measures when each frame arrives and passes the tracker the real elapsed time, counted in the same third-of-a-second frames as video. The Kalman filter scales both its motion and its noise by that amount. The two modes share one set of tuning values, and time-to-contact comes out in seconds at any frame rate.

**State per connection.** Each Socket.IO connection has its own tracker, made on connect and dropped on disconnect, so two browser tabs never mix ids. If more than 2 seconds pass between frames, tracking starts over, because positions that old say little about new ones.

**New objects wait before they can warn.** Two boxes seen a tenth of a second apart say little about speed: a pixel of jitter looks like fast motion. So in live mode an object has to be tracked for a third of a second before it can be part of a warning. Very noisy video, such as a webcam in a dark room, can still cause false ones, in both modes.

**Turning frames away.** The server works on one frame at a time per connection and accepts at most 15 a second. Any other frame gets a `frame_throttled` reply with the reason (`busy` or `rate`) instead of silence, because the client waits for a reply before sending the next one.

**Showing warnings.** The overlay draws what the latest frame says. The line under the video holds each warning for a second after its last frame, so a brief one can still be read.

## Limitations

**Image space, not real-world distance.** All proximity and time-to-contact math is in pixels. Perspective means two objects that look close in the image may be far apart in reality. True metric distance would require camera calibration or depth estimation.

**Thresholds are fixed pixel counts.** Two objects count as close when their centers are within 200 px or their edges within 20 px, whatever the frame size. In a 640 px wide webcam frame, 200 px is almost a third of the picture, so live mode marks more pairs as close than an HD video would. Warnings also need the pair to be closing, which keeps most of these from becoming one.

**Center to center.** Time-to-contact divides the distance between box centers, not edges, by the closing speed. Large objects touch before their centers meet, so the real margin is shorter than the number shown.

**Linear motion projection.** The collision estimate assumes constant-velocity, straight-line motion. Real vehicles accelerate and turn, so this is a first-order estimate valid over short time horizons, not a physics simulation.

## Stack

**Backend:** Python, Flask, Flask-SocketIO, ultralytics (YOLOv8), OpenCV, NumPy. The tracker, proximity, and collision logic are hand-written, not library black boxes.

**Frontend:** React 19, Vite, TypeScript. SVG overlays render bounding boxes, track IDs, proximity links, and collision-risk indicators. The live-webcam path uses Socket.IO with skip-if-busy backpressure to bound latency, and checks each reply's shape before drawing it.
