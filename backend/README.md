# Backend — Setup & Development

## Prerequisites

- Python 3.11+
- `pip` and `venv`

## Setup

```bash
cd backend

# Create and activate a virtual environment
python -m venv venv

# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

## Running

```bash
python app.py
```

The server starts on `http://localhost:5000`.

## Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/health` | Health check |
| POST | `/api/upload` | Detect objects in an image, or track them and flag collision risks in a video |

Live mode uses Socket.IO on the same port:

| Event | Direction | Payload |
|-------|-----------|---------|
| `frame` | client → server | `{frame_id, frame}`, where `frame` is the bytes of one JPEG |
| `detections` | server → client | `{frame_id, detections, proximity, collisions, width, height, inference_time_ms}` |
| `frame_throttled` | server → client | `{frame_id, reason}`, where `reason` is `busy` or `rate`. The frame was not processed |
| `detection_error` | server → client | `{frame_id, error}` |

## Running Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

The tests use stand-ins for the model, so they don't download its weights. `test_stream.py` in this folder is different: it's a manual script that sends one image to a running server.

## Project Layout

```
backend/
├── app.py              # Flask entry point
├── requirements.txt
├── requirements-dev.txt  # test and lint tools
├── ml/
│   ├── detector.py     # YOLOv8 wrapper
│   ├── tracker.py      # IoU + Kalman tracker
│   ├── perimeter.py    # Which objects are close together
│   ├── collision.py    # Time-to-contact risk
│   └── live.py         # State for one live connection
├── routes/
│   ├── filetype.py     # Recognizes uploads by their first bytes
│   ├── upload.py       # POST /api/upload
│   └── stream.py       # Socket.IO handlers
├── test_stream.py      # Manual script: send one image to a running server
└── tests/
```
