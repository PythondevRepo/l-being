# L-Being Web

Simulatore didattico per il linguaggio **L-Being**: due tank programmati dai studenti
si sfidano su un campo. Pensato per sollecitare il **pensiero computazionale**:
gli errori di sintassi e logica dello studente sono visibili e correggibili sul posto.

## Avvio rapido

```bash
./run.sh          # default: porta 8000
./run.sh 9000     # porta personalizzata
```

Poi apri **http://localhost:8000** nel browser.

Al primo avvio lo script crea un virtual environment in `.venv/` e installa le
dipendenze da `requirements.txt`. Tutte le librerie frontend (PixiJS, CodeMirror)
sono vendorate in `frontend/assets/vendor/`: **funziona offline**, nessuna CDN.

## Struttura

```
backend/
  app.py                      # entrypoint FastAPI + WebSocket
  engine/                     # pacchetto del nucleo del linguaggio
    lbeing.lark               # grammatica Lark
    lbeing_interpreter.py     # AST -> generatori di azioni
    LBeing.py / LBeing_utilities.py   # tank, proiettili, vettori
    lbeing_battlefield_web.py # campo di battaglia, collisioni, stato JSON
frontend/
  index.html, app.js, style.css
  assets/vendor/              # PixiJS e CodeMirror (offline)
```

## Il linguaggio L-Being

Ogni studente scrive il programma del proprio tank in un pannello CodeMirror.
Comandi disponibili (case-insensitive):

| Comando | Esempio | Effetto |
|---|---|---|
| `move <N>` o `move rnd` | `move 3` | avanza di N celle nella direzione attuale |
| `turn <direzione>` o `turn rnd` | `turn nord` | orienta il tank |
| `fire` | `fire` | spara un proiettile |
| `repeat <N> [ ... ] endrepeat` | `repeat 4 [ turn ovest ]` | ripete N volte le istruzioni (nidificabile) |

Direzioni: le 4 cardinali (`nord`, `sud`, `est`, `ovest`) e le 4 diagonali
(`nordest`, `nordovest`, `sudest`, `sudovest`). **Convenzione:** `nord` muove
verso l'alto a schermo; una direzione è `[delta_riga, delta_colonna]`.
Ogni tank ha 3 HP: i proiettili nemici lo distruggono dopo 3 colpi. Due
proiettili di shooter diversi nella stessa cella si cancellano a vicenda
(`bullet_clash`); i proiettili dello stesso shooter si sovrappongono.

Commenti con `#`. Maiuscole/minuscole irrilevanti.

## API backend

- `GET /` — interfaccia web
- `POST /validate` — body `{"code": "..."}` → `{"valid": bool, "error": str|null, "line": int|null, "column": int|null}` (messaggi in italiano)
- `WS /ws` — comandi: `{"action": "start", "code_a": "...", "code_b": "..."}`, `{"action": "step"}`, `{"action": "stop"}`; eventi: `{"type": "update", "state": {...}}`, `{"type": "error", "player": "A"|"B", ...}`, `{"type": "end_stage", "state": {...}}`

## Test backend

```bash
cd backend
../.venv/bin/python test_backend.py   # oppure: python test_backend.py
```