#!/usr/bin/env bash
#
# Avvia il simulatore L-Being Web.
# Uso:  ./run.sh [porta]        (default: 8000)
#
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PORT="${1:-${PORT:-8000}}"
PY="$ROOT/.venv/bin/python"

# All first run: create the virtual environment
if [ ! -x "$PY" ]; then
    if ! python3 -m venv --help >/dev/null 2>&1; then
        echo "Errore: modulo 'venv' non disponibile (su Debian/Ubuntu: apt install python3-venv)" >&2
        exit 1
    fi
    echo ">> Creazione venv in .venv ..."
    python3 -m venv "$ROOT/.venv"
    "$PY" -m pip install --upgrade pip >/dev/null
fi

# Install/update dependencies only if missing
if ! "$PY" -c 'import fastapi, uvicorn, lark, websockets' >/dev/null 2>&1; then
    echo ">> Installazione dipendenze da requirements.txt ..."
    "$PY" -m pip install -r requirements.txt
fi

echo ">> L-Being disponibile su:  http://localhost:$PORT"
cd "$ROOT/backend"
exec "$PY" -m uvicorn app:app --host 0.0.0.0 --port "$PORT"
