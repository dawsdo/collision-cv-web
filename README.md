# Collision CV Web

A web app that detects road users, tracks them, and warns when two are on course to meet. A Python/Flask backend runs YOLOv8 inference, a from-scratch tracker and a time-to-contact estimate; a React frontend draws the results over uploaded images, uploaded videos and a live webcam feed.

## Features

**Three input paths — all running real YOLOv8 (`yolov8s.pt`) inference:**

- **Image upload** — drag or select a JPG or PNG; `POST /api/upload` returns bounding boxes and image dimensions.
- **Video upload** — MP4, MOV, or WebM up to 60 seconds; the backend samples ~3 frames per second and returns tracked objects, close pairs and collision risks for each sampled moment.
- **Live webcam** — the browser captures frames at ~10 fps and sends them over Socket.IO; the server runs the same detection, tracking and collision steps on each one and replies as it finishes.

Detected classes: person, bicycle, car, motorcycle, bus, truck (confidence threshold: 0.4).

**Tracking and collision warnings (video and live):**

- Each object keeps an id from frame to frame, including through short gaps.
- A dashed yellow line joins objects that are close together.
- A red line with a countdown joins objects that are close *and* on course to meet within 1.5 seconds. Live mode also names them in a line under the video.
- Distances are measured in image pixels, not meters. This is a demo of the technique, not a safety system. See [ARCHITECTURE.md](ARCHITECTURE.md) for how it works and where it falls short.

**Live mode details:**

- Skip-if-busy backpressure: while a frame is in flight, newly captured frames are dropped rather than queued, keeping end-to-end latency bounded to one inference cycle.
- The server allows one frame at a time and at most 15 a second per connection.
- Live stats in the UI: capture fps, detection fps, round-trip latency, and dropped frame count.
- Camera-permission error handling (denied, not found, in-use-by-another-app).

## Tech Stack

**Backend:** Python, Flask, Flask-SocketIO, Flask-CORS, ultralytics (YOLOv8), OpenCV, NumPy

**Frontend:** React 19, Vite, TypeScript, socket.io-client, Framer Motion

**API surface:**
- `GET /api/health` — liveness check
- `POST /api/upload` — image or video detection
- Socket.IO events: `frame` (client → server), `detections` / `frame_throttled` / `detection_error` (server → client)

## Running Locally

**Prerequisites:** Python 3.11+ (needed by NumPy 2.4) and Node 22.13+ or 24+ (needed by ESLint 10 and Vitest 5). The model weights (`yolov8s.pt`) aren't in the repo; ultralytics downloads them the first time the backend runs a detection.

**First-time setup:**

```bash
# Backend
cd backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS/Linux
pip install -r requirements.txt
```

```bash
# Frontend
cd frontend
npm install
```

**Running (two terminals):**

```bash
# Terminal 1 — backend on :5000
cd backend
venv\Scripts\activate
python app.py
```

```bash
# Terminal 2 — frontend on :5173
cd frontend
npm run dev
```

Open `http://localhost:5173`. The backend status indicator in the header confirms the connection.

To point the frontend at a backend somewhere else, set `VITE_API_URL` in `frontend/.env.local`, and add the frontend's address to the allowed origins in `backend/app.py`.

> The first inference after startup is slower, because the model has to load. Detection speed in live mode depends on hardware — the app degrades gracefully by dropping frames rather than building a queue.

## Tests

```bash
# Backend: tracker, collision math, uploads and live mode, with a stand-in for the model
cd backend
pip install -r requirements-dev.txt
python -m pytest
```

```bash
# Frontend
cd frontend
npm run typecheck
npm run lint
npm test
```

GitHub Actions runs all of these, plus a production build, on every push to `main` and every pull request.

## Roadmap

- Deployment configuration (currently localhost-only over HTTP)
- The open items in [SECURITY.md](SECURITY.md) and the backlog in [AGENTS.md](AGENTS.md)
