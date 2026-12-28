from flask import Flask, jsonify
from flask_cors import CORS
from flask_socketio import SocketIO

from routes.stream import register_stream_handlers
from routes.upload import upload_bp

app = Flask(__name__)
# Reject uploads larger than 100 MB before they're buffered to disk. Flask
# raises 413 Request Entity Too Large once the request body exceeds this.
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024
CORS(app, origins=["http://localhost:5173"])
socketio = SocketIO(
    app,
    cors_allowed_origins=["http://localhost:5173", "http://localhost:5000"],
    # Largest single Socket.IO message. One live frame is one JPEG, far below this.
    max_http_buffer_size=2 * 1024 * 1024,
)

app.register_blueprint(upload_bp)
register_stream_handlers(socketio)


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    socketio.run(app, port=5000, debug=False, allow_unsafe_werkzeug=True)
