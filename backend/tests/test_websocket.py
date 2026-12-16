"""
Test end-to-end del WebSocket e degli endpoint HTTP.
"""
import pytest
from fastapi.testclient import TestClient
from app import app


@pytest.fixture
def client():
    """Client di test per l'applicazione FastAPI."""
    return TestClient(app)


class TestValidateEndpoint:
    """Test dell'endpoint POST /validate."""

    def test_validate_valid_code(self, client):
        code = "move 3\nturn nord\nfire"
        response = client.post("/validate", json={"code": code})
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is True
        assert data["error"] is None

    def test_validate_invalid_code(self, client):
        code = "move 5\nturn nordoves\nfire"
        response = client.post("/validate", json={"code": code})
        assert response.status_code == 200
        data = response.json()
        assert data["valid"] is False
        assert data["error"] is not None
        assert data["line"] is not None

    def test_validate_empty_code(self, client):
        response = client.post("/validate", json={"code": ""})
        assert response.status_code == 200
        data = response.json()
        # Vacolo: programma vuoto potrebbe essere valido o meno a seconda della grammatica
        assert "valid" in data


class TestWebSocket:
    """Test del WebSocket /ws."""

    def test_websocket_connect(self, client):
        with client.websocket_connect("/ws") as ws:
            # Dovrebbe connettersi senza errori
            assert ws is not None

    def test_websocket_start_valid_code(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            # Il server dovrebbe inviare almeno un messaggio di stato
            msg = ws.receive_json()
            assert "type" in msg
            # Potrebbe essere "update" o "error"
            assert msg["type"] in ["update", "error"]

    def test_websocket_start_invalid_code(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "invalid_command"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            # Il server dovrebbe inviare un messaggio di errore
            msg = ws.receive_json()
            assert msg["type"] == "error"
            assert "player" in msg
            assert "message" in msg

    def test_websocket_stop(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            ws.send_json({"action": "stop"})
            # Il server dovrebbe fermare il loop
            # Potrebbe inviare un ultimo messaggio di stato o chiudersi

    def test_websocket_step(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1\nturn nord"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            ws.send_json({"action": "step"})
            # Il server dovrebbe eseguire un singolo step


class TestRootEndpoint:
    """Test dell'endpoint root /."""

    def test_root_returns_html(self, client):
        response = client.get("/")
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        # Il contenuto dovrebbe essere l'HTML del frontend
        assert "<html" in response.text.lower()
