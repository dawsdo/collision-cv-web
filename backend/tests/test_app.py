from app import app, socketio

FRONTEND = "http://localhost:5173"


def test_health_check_is_open_to_the_frontend_only():
    client = app.test_client()
    response = client.get("/api/health", headers={"Origin": FRONTEND})
    assert response.json == {"status": "ok"}
    assert response.headers["Access-Control-Allow-Origin"] == FRONTEND
    elsewhere = client.get("/api/health", headers={"Origin": "http://example.com"})
    assert "Access-Control-Allow-Origin" not in elsewhere.headers


def test_live_socket_is_set_up():
    client = socketio.test_client(app)
    assert client.get_received()[0]["name"] == "connected"
    client.disconnect()


def test_socket_limits():
    engine = socketio.server.eio
    assert engine.max_http_buffer_size == 2 * 1024 * 1024
    assert "*" not in engine.cors_allowed_origins
