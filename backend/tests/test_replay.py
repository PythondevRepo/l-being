"""
Test per le estensioni didattiche della Fase 4:
- P1: replay JSON (registrazione per tick, cap, reset, action WS 'replay')
- P2: theater mode (riga corrente dell'istruzione nel messaggio 'update')
"""
import asyncio
import pytest
from fastapi.testclient import TestClient
from app import app, GameSession


class _FakeWebSocket:
    """WebSocket minimale per test unitari di GameSession (senza rete)."""

    def __init__(self):
        self.sent = []

    async def send_json(self, message):
        self.sent.append(message)


@pytest.fixture
def client():
    """Client di test per l'applicazione FastAPI."""
    return TestClient(app)


class TestReplayUnit:
    """Test unitari della registrazione replay in GameSession."""

    def test_replay_records_each_tick(self):
        session = GameSession()
        ws = _FakeWebSocket()

        async def scenario():
            await session.load_code("move 1", "move 1", ws)
            for _ in range(5):
                await session.step(ws)

        asyncio.run(scenario())
        assert len(session.replay_ticks) == 5
        assert session.replay_dropped == 0
        first = session.replay_ticks[0]
        assert first["tick"] == 1
        assert set(first) >= {"tick", "events", "a", "b", "lines"}
        assert session.last_code_a == "move 1"
        assert session.last_code_b == "move 1"

    def test_replay_reset_on_new_game(self):
        session = GameSession()
        ws = _FakeWebSocket()

        async def first_game():
            await session.load_code("move 1", "move 1", ws)
            for _ in range(3):
                await session.step(ws)

        async def second_game():
            await session.load_code("move 2", "move 2", ws)

        asyncio.run(first_game())
        assert len(session.replay_ticks) == 3
        asyncio.run(second_game())
        # Ogni nuova partita azzera il replay
        assert session.replay_ticks == []
        assert session.replay_dropped == 0

    def test_replay_cap(self):
        session = GameSession()
        ws = _FakeWebSocket()
        cap = GameSession.MAX_REPLAY_TICKS

        async def scenario():
            await session.load_code("move 1", "move 1", ws)
            for _ in range(cap + 10):
                await session.step(ws)

        asyncio.run(scenario())
        assert len(session.replay_ticks) == cap
        assert session.replay_dropped == 10


class TestTheaterModeWebSocket:
    """P2: il messaggio 'update' include la riga corrente di ogni programma."""

    def test_update_includes_current_lines(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1\nfire"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            msg = ws.receive_json()
            assert msg["type"] == "update"
            assert "lines" in msg
            # Al primo tick entrambi i programmi eseguono la riga 1 (move)
            assert msg["lines"]["A"] == 1
            assert msg["lines"]["B"] == 1

    def test_theater_lines_follow_execution(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1\nfire"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            observed = set()
            for _ in range(6):
                msg = ws.receive_json()
                if msg.get("type") == "update":
                    observed.add(msg["lines"]["A"])
            # Il programma loopta (move alla riga 1, fire alla riga 2):
            # la riga corrente alterna tra 1 e 2 ad ogni tick.
            assert observed == {1, 2}


class TestReplayWebSocket:
    """P1: l'action WS 'replay' restituisce i tick registrati."""

    def _request_replay(self, ws):
        """Invia la richiesta replay e attende la risposta (il loop 20 FPS
        intaglia messaggi di tipo diverso: si scarta fino al tipo 'replay')."""
        ws.send_json({"action": "replay"})
        for _ in range(300):
            msg = ws.receive_json()
            if msg.get("type") == "replay":
                return msg
        pytest.fail("messaggio 'replay' non ricevuto dal server")

    def test_replay_action_returns_recorded_ticks(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "move 1"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            # Accumula qualche tick prima di chiedere il replay
            for _ in range(3):
                ws.receive_json()
            replay = self._request_replay(ws)
            assert isinstance(replay["ticks"], list)
            assert replay["dropped"] == 0
            assert replay["code_a"] == code
            assert replay["code_b"] == code
            assert len(replay["ticks"]) >= 1
            tick = replay["ticks"][0]
            assert set(tick) >= {"tick", "events", "a", "b", "lines"}
            assert tick["a"]["alive"] in (True, False)
            assert tick["b"]["hp"] == 3

    def test_replay_ticks_contain_fire_events(self, client):
        with client.websocket_connect("/ws") as ws:
            code = "fire"
            ws.send_json({"action": "start", "code_a": code, "code_b": code})
            for _ in range(3):
                ws.receive_json()
            replay = self._request_replay(ws)
            # Il primo tick registra l'evento di sparo di entrambi i player
            events = replay["ticks"][0]["events"]
            assert any(e["type"] == "fire" for e in events)
