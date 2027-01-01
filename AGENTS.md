# Collision CV Web — repo guide

Real-time collision-risk estimation from video: YOLOv8 detection → from-scratch IoU +
Kalman tracker → proximity pairs → time-to-contact risk. Flask + Flask-SocketIO
backend, Vite + React 19 + TypeScript frontend. Local-dev only (not yet deployed).

Read alongside: `ARCHITECTURE.md` (pipeline design + thresholds) and `SECURITY.md`
(threat model and known limitations) — both are accurate and kept honest.

## Commands

```bash
# Backend (venv lives IN the repo at backend/venv — excluded from all tooling)
backend\venv\Scripts\activate          # Windows
python backend/app.py                  # serves :5000 (HTTP + Socket.IO)
cd backend && python -m pytest         # needs requirements-dev.txt; no model weights needed

# Frontend
npm --prefix frontend run dev          # Vite on :5173
npm --prefix frontend run build        # tsc -b && vite build
npm --prefix frontend run lint
npm --prefix frontend run typecheck
npm --prefix frontend test             # Vitest, runs once

pre-commit run --all-files             # gitleaks, hygiene, ruff, frontend tsc+eslint
```

## Architecture map

Backend:
- `backend/app.py` — Flask app. CORS locked to :5173; `MAX_CONTENT_LENGTH` 100 MB;
  Socket.IO `max_http_buffer_size` 2 MB (live frames are ~30–100 KB JPEGs).
- `backend/ml/detector.py` — singleton YOLO wrapper. **Inference is serialized behind
  `_inference_lock`**: ultralytics `predict()` is not guaranteed thread-safe and one
  model instance is shared by the upload route and every WebSocket frame. Keep any new
  inference call inside `YOLODetector.detect()` (or take the lock).
- `backend/ml/tracker.py` — hand-rolled SORT-style tracker (IoU matching + 6-state
  constant-velocity Kalman). Pure Python/numpy, no model dependency — unit-testable.
  `update(detections, dt)` takes elapsed time in frames: 1 for video, measured for live.
- `backend/ml/live.py` — state for one live connection: frame limits plus its own
  tracker. Converts real elapsed time to the tracker's 1/3-second frames, so live and
  video share the same tuning. Keep the two in step if either changes.
- `backend/ml/perimeter.py` / `collision.py` — proximity pairs (O(n²) centers+gaps)
  and TTC risk. Pure functions; thresholds documented in ARCHITECTURE.md.
- `backend/routes/upload.py` — image/video upload → full pipeline (detect → track →
  proximity → collision). Random tempfile names (no path traversal), cleanup in
  `finally`, extension allowlist plus a check of the file's first bytes
  (`routes/filetype.py`).
- `backend/routes/stream.py` — Socket.IO `frame` handler → same pipeline as video, with
  one `LiveSession` per connection (made on connect, dropped on disconnect). **One frame
  at a time and at most 15 a second per sid**; frames turned away get a
  `frame_throttled` reply — never drop silently, the client tracks its in-flight frame
  and would jam forever without a response.
- Clients only ever see generic error strings. Log the details instead.

Frontend:
- `frontend/src/config.ts` — **the only place the backend origin lives**
  (`VITE_API_URL`, falls back to localhost:5000). Never hardcode URLs elsewhere.
- `frontend/src/hooks/useFrameCapture.ts` — getUserMedia → canvas → JPEG blobs at a
  fixed FPS. Reports camera failures via the `onError` callback (event context), not
  by syncing state in effects. Cleanup is thorough — keep it that way.
- `frontend/src/lib/liveStream.ts` — Socket.IO controller, including the client-side
  backpressure: skip-if-busy, one frame in flight. `LiveMode.tsx` counts the drops.
- `frontend/src/lib/parse.ts` — runtime checks for everything the backend sends. Update
  it together with `src/types/detections.ts` when a payload changes.
- `frontend/src/components/SceneOverlay.tsx` — the one overlay for images, video and
  live, made of three SVG layers (BoundingBox / Proximity / CollisionRisk).
- `frontend/src/lib/warnings.ts` — turns live risks into the warning line, and holds
  each one briefly so it can be read.

## Conventions

- TypeScript (strict) on the frontend; ruff (check + format) on the backend — both
  enforced by pre-commit and by GitHub Actions (`.github/workflows/ci.yml`).
- Python deps exact-pinned in `backend/requirements.txt`.
- Never commit model weights (`*.pt`) or test media — gitignored and blocked by the
  large-file hook.
- The dev server runs via `allow_unsafe_werkzeug=True` deliberately (local-only,
  binds 127.0.0.1). Replace with a real WSGI/ASGI server before any deployment.

## Backlog

| Pri | Item |
|-----|------|
| P1 | Update dependencies that have open advisories (`npm audit`), Vite and `ws` first. `ws` is held at 8.21.0 by an override in `package.json` |
| P2 | Scale the proximity thresholds with frame size; they are fixed pixel counts now |
| P2 | Drop unused `python-dotenv` from requirements, or start using it |
| P2 | Remove the unused `src/assets/hero.png` and `public/icons.svg` |
