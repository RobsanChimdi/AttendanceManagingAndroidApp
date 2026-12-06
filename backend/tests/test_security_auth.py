from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import app
from app.security.jwt import create_access_token
from app.services.websocket_manager import ws_manager


client = TestClient(app)


def test_sensitive_routes_require_authentication():
    assert client.get("/classes/").status_code == 401
    assert client.get("/dashboard/statistics").status_code == 401
    assert client.get("/reports/attendance").status_code == 401


def test_websocket_rejects_missing_authentication():
    with client.websocket_connect("/ws/notifications") as websocket:
        websocket.send_text("not-a-bearer-token")
        try:
            websocket.receive_text()
        except WebSocketDisconnect as error:
            assert error.code == 1008
        else:
            raise AssertionError("Unauthenticated WebSocket was not rejected")


def test_websocket_channel_comes_from_authenticated_role():
    token = create_access_token(
        {"sub": "1", "role": "TEACHER", "email": "teacher@example.com"}
    )
    with client.websocket_connect("/ws/notifications") as websocket:
        websocket.send_text(f"Bearer {token}")
        assert websocket.receive_json()["channel"] == "teacher"
        websocket.send_text("ping")
        assert websocket.receive_json()["event"] == "pong"

    assert not ws_manager.active_connections
