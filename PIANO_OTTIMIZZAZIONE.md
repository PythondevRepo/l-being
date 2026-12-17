# Piano di Ottimizzazione — L-Being Web

Analisi del 2026-12-14. Stima totali: ~5-6 giorni uomo per le fasi 0-3, più il tempo per la fase 4 (estensioni didattiche).

## Fase 0 — Igiene e infrastruttura (0,5 giorni) ✅ COMPLETATA (2026-12-14)

- [x] Creare `requirements.txt` (fastapi, uvicorn, lark, websockets) e `.gitignore` (`__pycache__/`, `.venv/`, `*.pyc`)
- [x] Creare `README.md` con istruzioni di avvio e riferimento del linguaggio L-Being
- [x] Eliminare i file orfani `frontend/js/main.js` e `frontend/css/style.css` (non referenziati da `index.html`)
- [x] Percorsi assoluti in `app.py`: `Path(__file__).parent` al posto di `"../frontend/..."` e `"engine/lbeing.lark"` → il server funziona da qualsiasi directory
- [x] Renderire `engine/` un pacchetto vero: `engine/__init__.py`, import relativi uniformati (via il `sys.path` hack)
- [x] Script di avvio `run.sh` (crea venv, installa dipendenze, avvia uvicorn)
- [x] Vendorizzare le librerie frontend (PixiJS, CodeMirror) invece di CDN → funzionamento offline in aula

## Fase 1 — Correzione bug e UX per studenti (1 giorno) — PRIORITÀ ✅ COMPLETATA (2026-12-14)

- [x] **Segnalare gli errori di sintassi allo studente**:
  - endpoint `POST /validate` che ritorna `{valid, error, line, column}` usando le eccezioni Lark (messaggi in italiano)
  - messaggio WebSocket `{"type": "error", "player": "A"|"B", "message": ..., "line": ..., "column": ...}` all'avvio e a runtime (il generatore del player in errore viene disabilitato, l'altro continua)
  - nel frontend: pannello errori dedicato (`#error-a`/`#error-b`) accanto agli editor
  - non più `print()` nel loop 20 FPS: log una tantum per sessione (`_log_once`)
- [x] **Correggere la semantica delle direzioni**: `turn nord` ora muove verso l'alto a schermo. Convenzione: direzione = `[delta_riga, delta_col]` tuple plain; `reset()` sceglie 1 tra le 4 cardinali (niente diagonalità alla nascita); `__init__.direction = [0, 1]` (est)
- [x] Rinominare `dimX`/`dimY` in modo non ambiguo (`cols`/`rows`) con deprecazione morbida nel payload JSON (rimozione prevista Fase 2)
- [x] Decidere e implementare o rimuovere il campo `energy` (ora sempre 100) → **implementato come HP reali**: `hp`/`maxHp=3` nel payload, 3 colpi distruggono un tank, barra HP nel frontend, eventi `hit`/`destroyed` nel battle-log
- [x] Collisione proiettile-proiettile: solo tra shooter diversi (i proiettili dello stesso shooter si sovrappongono senza annullarsi), evento `{"type": "bullet_clash"}`

## Fase 2 — Robustezza backend (1 giorno) ✅ COMPLETATA (2026-12-15)

- [x] Parser Lark istanza unica condivisa (costruzione LALR una volta al startup, non per ogni connessione) + cache AST LRU (`OrderedDict`, max 64 programmi) sul testo del programma riutilizzata tra sessioni
- [x] Limiti di ingresso: dimensione massima del codice sorgente (64 KB UTF-8, messaggio italiano), numero massimo connessioni WS simultanee (100, close code 1013), protezione da `repeat 999999999` (cap `MAX_REPEAT_STEPS = 10.000`, override per classe da parte dell'insegnante)
- [x] Sostituire `print()` con il modulo `logging` (logger `lbeing.app` / `lbeing.interpreter`, contesto sessione/player con `session_id`, log una tantum per sessione via `_log_once`)
- [x] Test pytest in `backend/tests/`: grammatica (casi validi/non validi), interprete (move/turn/fire/repeat/rnd, cache, cap repeat), campo di battaglia (collisioni, wrapping, proiettili), end-to-end WebSocket con `TestClient` — **40 test verdi**
- [x] `test_backend.py` (script-style) rimosso e sostituito dalla suite pytest `backend/tests/`

## Fase 3 — Frontend (1-2 giorni) ✅ COMPLETATA (2026-12-15)

- [x] URL WebSocket dinamico: `WS_URL = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws"` in `app.js` (funziona in locale e raggiunto dalla LAN in aula)
- [x] **Syntax highlighting del linguaggio L-Being**: mode CodeMirror custom in `frontend/lbeing-mode.js` (comandi move/turn/fire/repeat/endrepeat → `keyword`, direzioni → classe custom `cm-lbeing-dir`, `rnd` → `atom`, numeri, commenti `#`), case-insensitive come la grammatica
- [x] Validazione client-side on-the-fly con debounce (400 ms) via `POST /validate`, messaggio con riga/colonna + riga con errore evidenziata nell'editor; messaggi d'errore Lark tradotti in italiano (`_lark_detail_it`: parola sconosciuta, carattere non valido, endrepeat mancante)
- [x] Rendering direzione tank (rotazione sprite): i tank sono frecce orientate con `rotation = atan2(delta_riga, delta_col)` (0 = est, -π/2 = nord); tank distrutto → grigio + alpha 0.5
- [x] Object pooling per i Graphics PixiJS dei proiettili: layer dedicato `bulletsLayer`, i Graphics vengono riusati e solo nascosti (niente `removeChildren()` per tick); tank = 2 sprite persistenti aggiornate in-place
- [x] Localizzazione UI in italiano: `lang="it"`, tutti i label/messaggi in italiano (Disconnesso/Connesso, Turno: N, Pronto, Vivo/Distrutto, messaggi di fine partita, alert di caricamento file)
- [x] Pacchetti esempio `.lbng` inclusi e caricabili con un click: `frontend/examples/{pattugliatore,difensore,cecchino}.lbng` serviti da `/static/examples/`, pulsanti "Esempi" in ogni pannello player
- [x] Statistiche vincite persistite in `localStorage` (chiave `lbeing-stats`: partite totali, vittorie A/B, percentuale)

## Fase 4 — Estensioni didattiche (opzionale, per sollecitare il pensiero computazionale)

> Ordine consigliato (2026-12-15): dal minor al maggior impatto architetturale; ogni item lascia il progetto avviabile e testato.

- [x] **P1 — Export della partita (replay JSON)** per devoir in classe 🟢 *sforzo basso* — fatto 2026-12-16: `GameSession` registra per tick `{tick, events, a, b, lines}` (cap `MAX_REPLAY_TICKS=2000`, contatore `replay_dropped`, reset a ogni `load_code`); action WS `replay` restituisce ticks+dropped+sorgenti; frontend: pulsante "Scarica replay" → blob JSON. 7 test in `tests/test_replay.py`.
- [x] **P2 — Modalità "spia/Theater"**: highlight della riga dell'istruzione in esecuzione 🟡 *sforzo medio* — fatto 2026-12-16: keyword nominate in `lbeing.lark` (MOVE_KW ecc.) così ogni istruzione ha un `Token.line` 1-based; interprete espone `current_line`; payload WS `update` include `lines: {A, B}`; frontend evidenzia con `addLineClass` + classe `.lbeing-exec-line`. Limite noto: l'interprete singleton condivide le righe tra sessioni simultanee (accettato in aula, da monitorare).
- [x] **P3 — Ostacoli/muri nel campo** (pathfinding obbligato) 🟡 *sforzo medio* — fatto 2026-12-17: `generate_walls(dimX, dimY, seed)` a livello di modulo con simmetria puntuale e determinismo col seed; flag `with_walls` (default False per retrocompatibilità, abilitato in `app.py`); `walls: set[(x,y)]` stabile tra i round; blocco del movimento in `lbeingMove` via `_wall_blocks_move` (replica esatta della semantica di wrapping di `__checkBound`, incluso disp > campo); i muri assorbono i proiettili in `update_logic`; protezione spawn deterministica (`_respawn_off_wall`); `get_state()` espone `"walls"` ordinata; frontend: `wallsLayer` sotto i tank con cache JSON, colore marrone 0x795548 + legenda in index.html. 14 test in `tests/test_walls.py` (suite: 61 passed). Dipendenze: nessuna — terreno preparato per `seeWall` (P4).
- [ ] **P4 — Condizionali e variabili + sensori/distanza** (`if ... endif`, `set`, `seeEnemy`, `seeWall`, `distanceTo`) 🔴 *sforzo alto* — da progettare e implementare come **blocco unico** (grammatica Lark → interprete → mode CodeMirror → test): i sensori da soli hanno valore didattico scarso, esplode solo con i condizionali (es. inseguimento del nemico). Nota: `ask` (input a metà esecuzione) rompe il modello attuale "due programmi in parallelo fire-and-forget" (richiede prompt via WS e pausa della simulazione) — valutare come sotto-item separato. Dipendenze: meglio dopo P3.
- [ ] **P5 — Torneo N-players con classifica lato server** (persistenza su SQLite) 🔴 *sforzo molto alto* — l'intero modello è 1v1 (`lbeingA`/`lbeingB` in engine, payload WS e frontend): generalizzare a N tank, lobby/pareggiamento, schema SQLite. Competitivo in classe. Dipendenze: da fare per ultimo.

## Fase 5 — Consegna (opzionale)

- [ ] Configurazione host/porta via variabili d'ambiente (`HOST`/`PORT`) — banale, utile subito per il deployment in aula (`run.sh` già accetta `PORT` e binda su `0.0.0.0`)
- [ ] `Dockerfile` single-stage (python:3.12-slim + requirements + uvicorn) — facile: il frontend è statico montato da FastAPI, basta un solo image; utile solo se le macchine dell'aula sono eterogenee
- [x] ~~Opzionale: build frontend con bundler~~ — **rifiutato**: file statici senza build = trasparenza didattica e semplicità in aula (deciso 2026-12-15)

## Ordine di esecuzione consigliato

0 → 1 → 2 → 3 ✅ (completate). Le fasi 4-5 solo dopo validazione con utenti reali (studenti).
Ogni fase deve lasciare il progetto in stato avviabile e testato.