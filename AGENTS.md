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
cd backend && python -m pytest tests/ # unit tests (pure math, no model needed)

# Frontend
npm --prefix frontend run dev          # Vite on :5173
npm --prefix frontend run build        # tsc -b && vite build
npm --prefix frontend run lint
npm --prefix frontend run typecheck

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
- `backend/ml/perimeter.py` / `collision.py` — proximity pairs (O(n²) centers+gaps)
  and TTC risk. Pure functions; thresholds documented in ARCHITECTURE.md.
- `backend/routes/upload.py` — image/video upload → full pipeline (detect → track →
  proximity → collision). Random tempfile names (no path traversal), cleanup in
  `finally`, extension allowlist.
- `backend/routes/stream.py` — Socket.IO `frame` handler → detect only (no tracking on
  the live path, by design). **Per-sid throttle at 15 frames/sec**; throttled frames
  get a `frame_throttled` reply — never drop silently, the client tracks its in-flight
  frame and would jam forever without a response.

Frontend:
- `frontend/src/config.ts` — **the only place the backend origin lives**
  (`VITE_API_URL`, falls back to localhost:5000). Never hardcode URLs elsewhere.
- `frontend/src/hooks/useFrameCapture.ts` — getUserMedia → canvas → JPEG blobs at a
  fixed FPS. Reports camera failures via the `onError` callback (event context), not
  by syncing state in effects. Cleanup is thorough — keep it that way.
- `frontend/src/lib/liveStream.ts` — Socket.IO controller. Client-side backpressure
  lives in `LiveMode.tsx`: skip-if-busy, one frame in flight, drops counted.
- `frontend/src/components/` — Upload/Live modes plus SVG overlay layers
  (BoundingBox / Proximity / CollisionRisk).

## Conventions

- TypeScript on the frontend; ruff (check + format) on the backend — both enforced by
  pre-commit.
- Python deps exact-pinned in `backend/requirements.txt`.
- Never commit model weights (`*.pt`) or test media — gitignored and blocked by the
  large-file hook.
- The dev server runs via `allow_unsafe_werkzeug=True` deliberately (local-only,
  binds 127.0.0.1). Replace with a real WSGI/ASGI server before any deployment.

## Backlog (reviewed 2026-07, P0 items done)

| Pri | Item |
|-----|------|
| P1 | Expand pytest suite: Kalman tracker on synthetic trajectories, greedy IoU matching assignment, TTC math (closing vs diverging, zero-distance edge) — the seed tests in `tests/test_detector.py` cover IoU only |
| P1 | Enable `"strict": true` in `frontend/tsconfig.app.json` + `tsconfig.node.json`; fix fallout |
| P1 | Type the socket boundary: interface + runtime guard for the `detections` payload (`liveStream.ts`), replace the `as Promise<UploadResponse>` cast |
| P1 | Magic-byte validation on uploads (JPEG/PNG/MP4 signatures) in addition to the extension allowlist |
| P2 | Dedupe overlay geometry (`byId` map + `boxCenter`) shared by the three SVG layer components |
| P2 | `BackendStatus` re-poll every ~15s (currently one-shot on mount) |
| P2 | Return generic error strings to clients (exception class names currently leak) |
| P2 | Drop unused `python-dotenv` from requirements, or start using it |
| P2 | Replace the Vite-template `frontend/README.md` with a real one |
