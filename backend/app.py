from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from pathlib import Path
from uuid import uuid4
from datetime import datetime
import asyncio
import logging
import sys

# Percorsi ancore al file, non alla CWD: il server funziona da qualsiasi directory.
BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"
GRAMMAR_PATH = BACKEND_DIR / "engine" / "lbeing.lark"

# Rende il pacchetto `engine` importabile anche avviando uvicorn da un'altra directory.
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from engine.lbeing_battlefield_web import LBeingBattleFieldWeb
from engine.lbeing_interpreter import LBeingInterpreter, LBeingSyntaxError
from engine.LBeing import LBeing

"""
Backend dell'applicazione Web L-Being.
Utilizza FastAPI per servire l'interfaccia frontend e gestire la comunicazione WebSocket
per la simulazione in tempo reale.
"""

# --- Logging -----------------------------------------------------------------
# basicConfig è no-op se il root logger ha già handler (es. uvicorn): in quel caso
# i messaggi passano dalla configurazione dell'host.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("lbeing.app")

# --- Limiti di ingresso -------------------------------------------------------
MAX_CODE_BYTES = 64 * 1024        # 64 KB per programma: più che sufficiente in didattica
MAX_WS_CONNECTIONS = 100          # connessione WS simultanee (aula completa + margini)

app = FastAPI()

# Serve frontend static files
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

@app.get("/")
async def get():
    """
    Endpoint root che serve la pagina HTML principale.
    """
    # Return index.html
    with open(FRONTEND_DIR / "index.html", "r") as f:
        return HTMLResponse(content=f.read())

# Interprete condiviso (costruisce il parser LALR una sola volta per processo).
_shared_interpreter = None

def get_interpreter():
    global _shared_interpreter
    if _shared_interpreter is None:
        _shared_interpreter = LBeingInterpreter(grammar_text=GRAMMAR_PATH.read_text(encoding="utf-8"))
    return _shared_interpreter

@app.post("/validate")
async def validate(request: Request):
    """
    Validazione di sintassi on-demand (usata dal frontend prima di avviare la partita).

    Body:  {"code": "<programma L-Being>"}
    Risposta: {"valid": bool, "error": str|None, "line": int|None, "column": int|None}
    """
    try:
        data = await request.json()
    except Exception:
        return JSONResponse({"valid": False, "error": "Richiesta non valida (atteso JSON).", "line": None, "column": None})
    code = data.get("code", "")
    if not isinstance(code, str):
        return JSONResponse({"valid": False, "error": "Il campo 'code' deve essere una stringa.", "line": None, "column": None})
    too_big = _code_too_large(code)
    if too_big:
        return JSONResponse({"valid": False, "error": too_big, "line": None, "column": None})
    return JSONResponse(get_interpreter().validate(code))


def _code_too_large(code):
    """
    Restituisce un messaggio di errore in italiano se il codice supera MAX_CODE_BYTES,
    altrimenti None. Il limite protegge parser e memoria da sorgenti enormi.
    """
    size = len(code.encode("utf-8"))
    if size > MAX_CODE_BYTES:
        limit_kb = MAX_CODE_BYTES // 1024
        return f"Il programma supera il limite di {limit_kb} KB ({size} byte). Riduci il codice."
    return None

class GameSession:
    """
    Gestisce una sessione di gioco per una connessione WebSocket.
    Mantiene lo stato del campo di battaglia e i generatori di istruzioni per i due giocatori.
    """
    # P1 — replay JSON: numero massimo di tick registrati per partita.
    # 2000 tick ≈ 100 secondi di gioco a 20 FPS: più di quanto serva in aula.
    MAX_REPLAY_TICKS = 2000

    def __init__(self):
        """
        Inizializza una nuova sessione con un campo di battaglia vuoto e l'interprete condiviso.
        """
        self.session_id = uuid4().hex[:8]  # contesto nei log: correla i messaggi di una sessione
        # P3 — il campo web ha gli ostacoli (muri) attivi: layout point-symmetric,
        # generato una volta per sessione e stabile tra i round.
        self.battlefield = LBeingBattleFieldWeb(dimX=40, dimY=20, with_walls=True)
        self.interpreter = get_interpreter()
        self.gen_a = None
        self.gen_b = None
        self.running = False
        self.run_task = None  # Track the running task
        self._logged_errors = set()  # log una tantum per tipo di errore (niente spam nel loop 20 FPS)
        # P1 — replay JSON: un record per tick (eventi + stato dei tank),
        # azzerato a ogni nuova partita (load_code).
        self.replay_ticks = []
        self.replay_dropped = 0   # tick non registrati per vượtato MAX_REPLAY_TICKS
        self.last_code_a = ""
        self.last_code_b = ""
        
    def _load_player(self, player, code):
        """
        Valida EAGER il codice di un player e prepara il generatore.
        Restituisce un dict di errore (o None) in caso di sintassi non valida.
        """
        if code is None:
            return None
        try:
            gen = self.interpreter.create_generator(code, self.battlefield, 0 if player == "A" else 1)
            if player == "A":
                self.gen_a = gen
            else:
                self.gen_b = gen
            return None
        except LBeingSyntaxError as e:
            if player == "A":
                self.gen_a = None
            else:
                self.gen_b = None
            return {"type": "error", "player": player, "message": e.message, "line": e.line, "column": e.column}
        except Exception as e:
            # Errore inatteso: log una tantum e messaggio generico allo studente
            self._log_once(f"load-{player}", f"Errore caricamento player {player}: {e}")
            if player == "A":
                self.gen_a = None
            else:
                self.gen_b = None
            return {"type": "error", "player": player, "message": "Errore interno nel programma. Contatta l'insegnante.", "line": None, "column": None}

    def _log_once(self, key, message, level=logging.ERROR):
        if key not in self._logged_errors:
            self._logged_errors.add(key)
            logger.log(level, "[sessione %s] %s", self.session_id, message)

    async def load_code(self, code_a, code_b, websocket: WebSocket):
        """
        Carica ed inizializza i programmi per i due giocatori.
        Gli errori di sintassi vengono inviati subito al client (messaggio per player).

        Args:
            code_a (str): Codice sorgente per il Player A.
            code_b (str): Codice sorgente per il Player B.
            websocket (WebSocket): connessione per inviare eventuali messaggi di errore.
        """
        # Limite di dimensione: protegge parser e memoria da sorgenti enormi.
        # Il codice eccessivo non viene caricato (gen_a/gen_b rimangono None).
        oversized_a = _code_too_large(code_a) if isinstance(code_a, str) else None
        oversized_b = _code_too_large(code_b) if isinstance(code_b, str) else None
        if oversized_a:
            logger.warning("[sessione %s] codice player A troppo grande", self.session_id)
            await websocket.send_json({
                "type": "error", "player": "A",
                "message": oversized_a, "line": None, "column": None
            })
        if oversized_b:
            logger.warning("[sessione %s] codice player B troppo grande", self.session_id)
            await websocket.send_json({
                "type": "error", "player": "B",
                "message": oversized_b, "line": None, "column": None
            })

        err_a = self._load_player("A", None if oversized_a else code_a)
        err_b = self._load_player("B", None if oversized_b else code_b)
        for err in (err_a, err_b):
            if err:
                await websocket.send_json(err)
        self.battlefield.resetStage()
        # P1 — nuova partita: il replay riparte da zero e conserva i sorgenti
        # caricati (utili per il download JSON del replay).
        self.replay_ticks = []
        self.replay_dropped = 0
        self.last_code_a = code_a if isinstance(code_a, str) else ""
        self.last_code_b = code_b if isinstance(code_b, str) else ""
        self.running = True

    async def step(self, websocket: WebSocket):
        """
        Esegue un singolo passo della simulazione e invia l'aggiornamento al client.
        
        Args:
            websocket (WebSocket): La connessione attiva per inviare gli aggiornamenti JSON.
        """
        if self.battlefield.endStage:
            await websocket.send_json({"type": "end_stage", "state": self.battlefield.get_state()})
            self.battlefield.resetStage()
            return

        # Step Player A
        try:
            if self.gen_a:
                action = next(self.gen_a)
                action()
        except StopIteration:
            pass
        except Exception as e:
            await self._handle_runtime_error("A", e, websocket)

        # Step Player B
        try:
            if self.gen_b:
                action = next(self.gen_b)
                action()
        except StopIteration:
            pass
        except Exception as e:
            await self._handle_runtime_error("B", e, websocket)
            
        self.battlefield.clearSpace()
        self.battlefield.update_logic()
        
        state = self.battlefield.get_state()
        # P2 — theater mode: includi la riga corrente di ogni programma
        # così il frontend può evidenziarla nell'editor.
        cur_lines = self.interpreter.current_line
        await websocket.send_json({
            "type": "update",
            "state": state,
            "lines": {"A": cur_lines.get(0), "B": cur_lines.get(1)},
        })
        # P1 — registra il tick per il replay JSON (snapshot leggero).
        if len(self.replay_ticks) < self.MAX_REPLAY_TICKS:
            self.replay_ticks.append(self._record_tick(state))
        else:
            self.replay_dropped += 1
        self.battlefield.clear_events()

    def _record_tick(self, state):
        """
        P1 — costruisce il record di un tick per il replay JSON.
        Snapshot leggero: posizioni/HP dei tank, eventi del tick e riga
        corrente di ciascun programma (P2 — theater mode).
        """
        lines = self.interpreter.current_line
        return {
            "tick": len(self.replay_ticks) + 1,
            "events": state["events"],  # già una copia indipendente per get_state()
            "a": {
                "x": state["lbeingA"]["x"], "y": state["lbeingA"]["y"],
                "alive": state["lbeingA"]["alive"], "hp": state["lbeingA"]["hp"],
            },
            "b": {
                "x": state["lbeingB"]["x"], "y": state["lbeingB"]["y"],
                "alive": state["lbeingB"]["alive"], "hp": state["lbeingB"]["hp"],
            },
            "lines": {"A": lines.get(0), "B": lines.get(1)},
        }

    async def _handle_runtime_error(self, player, error, websocket):
        """
        Gestisce un errore a runtime del programma di un player: notifica il client
        e disabilita il generatore del player in errore (l'altro continua).
        """
        self._log_once(f"runtime-{player}", f"Errore runtime player {player}: {error}")
        if player == "A":
            self.gen_a = None
        else:
            self.gen_b = None
        try:
            await websocket.send_json({
                "type": "error", "player": player,
                "message": "Errore a runtime: il programma di questo player è stato fermato.",
                "line": None, "column": None
            })
        except Exception:
            pass  # connessione già chiusa: il loop terminerà al prossimo receive

    async def run_loop(self, websocket: WebSocket):
        while self.running:
            await self.step(websocket)
            await asyncio.sleep(0.05) # ~20 FPS

# Contatore di connessioni WS attive: limita l'afflusso simultaneo in aula.
_active_ws_connections = 0

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global _active_ws_connections
    await websocket.accept()

    if _active_ws_connections >= MAX_WS_CONNECTIONS:
        logger.warning("Rifiutata connessione: limite di %d WS simultanee raggiunto", MAX_WS_CONNECTIONS)
        await websocket.close(code=1013, reason="Limite di connessioni raggiunto, riprova più tardi")
        return

    _active_ws_connections += 1
    session = GameSession()
    logger.info("[sessione %s] client connesso (%d connessioni attive)", session.session_id, _active_ws_connections)

    try:
        while True:
            try:
                data = await websocket.receive_json()
            except Exception:
                # Messaggio non-JSON o chiusura anomala: chiudi la sessione con cortesia.
                break

            action = data.get('action') if isinstance(data, dict) else None

            if action == 'start':
                # Only load if code is provided, otherwise resume or start with existing
                if 'code_a' in data:
                    await session.load_code(data['code_a'], data.get('code_b'), websocket)
                
                # Cancel previous task if exists
                if session.run_task and not session.run_task.done():
                    session.run_task.cancel()
                    try:
                        await session.run_task
                    except asyncio.CancelledError:
                        pass
                
                session.running = True
                session.run_task = asyncio.create_task(session.run_loop(websocket))
                
            elif action == 'stop':
                session.running = False
                if session.run_task:
                    session.run_task.cancel()
                    try:
                        await session.run_task
                    except asyncio.CancelledError:
                        pass
            
            elif action == 'step':
                session.running = False # Stop auto loop if running
                if session.gen_a is None:
                    # If no code loaded, load defaults? 
                    # For now assume client sends start first, or we do nothing.
                    pass
                else:
                    await session.step(websocket)

            elif action == 'replay':
                # P1 — invia i tick registrati come replay scaricabile (JSON).
                await websocket.send_json({
                    "type": "replay",
                    "ticks": session.replay_ticks,
                    "dropped": session.replay_dropped,
                    "code_a": session.last_code_a,
                    "code_b": session.last_code_b,
                })

            elif action is None:
                logger.warning("[sessione %s] messaggio senza 'action' ignorato", session.session_id)

    except WebSocketDisconnect:
        logger.info("[sessione %s] client disconnect", session.session_id)
        session.running = False
        if session.run_task:
            session.run_task.cancel()
            try:
                await session.run_task
            except asyncio.CancelledError:
                pass
    finally:
        _active_ws_connections -= 1
        logger.info("[sessione %s] connessione chiusa (%d attive)", session.session_id, _active_ws_connections)
