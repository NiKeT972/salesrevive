#!/usr/bin/env bash
# SalesRevive one-command start for macOS / Linux.
# Needs Python 3.11 or 3.12. Node.js 18+ only to build the web UI (Phase 6+).
set -euo pipefail
cd "$(dirname "$0")"

# ---- pick a Python 3.11/3.12 interpreter ----
PY="${PYTHON:-}"
if [ -z "$PY" ]; then
  for c in python3.12 python3.11 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info[:2] in ((3,11),(3,12)) else 1)'; then
      PY="$c"; break
    fi
  done
fi
if [ -z "$PY" ]; then
  echo "[SalesRevive] Python 3.11 or 3.12 is required (set PYTHON=/path/to/python to choose one)."; exit 1
fi

# ---- virtual environment + packages (re-installs only when requirements.txt changes) ----
if [ ! -d backend/.venv ]; then
  echo "[SalesRevive] Creating virtual environment with $PY ..."
  "$PY" -m venv backend/.venv
fi
# shellcheck disable=SC1091
source backend/.venv/bin/activate
if ! cmp -s backend/requirements.txt backend/.venv/requirements.installed; then
  echo "[SalesRevive] Installing Python packages - first run takes a few minutes..."
  python -m pip install --upgrade pip >/dev/null
  python -m pip install -r backend/requirements.txt
  cp backend/requirements.txt backend/.venv/requirements.installed
fi

# ---- settings ----
if [ ! -f .env ]; then
  cp .env.example .env
  echo "[SalesRevive] Created .env from .env.example - demo mode, no keys needed."
fi

# ---- database ----
echo "[SalesRevive] Preparing the synthetic database..."
(cd backend && python -m app.db.seed)

# ---- web UI (built once, if the frontend exists and Node.js is installed) ----
if [ -f frontend/package.json ] && [ ! -f frontend/dist/index.html ]; then
  if command -v npm >/dev/null 2>&1; then
    echo "[SalesRevive] Building the web UI..."
    (cd frontend && npm install && npm run build)
  else
    echo "[SalesRevive] Node.js not found - skipping the web UI build. The API still works."
  fi
fi

echo
echo "[SalesRevive] Starting on http://localhost:8000  (Ctrl+C to stop)"
( sleep 3; (command -v open >/dev/null && open http://localhost:8000) || (command -v xdg-open >/dev/null && xdg-open http://localhost:8000) || true ) >/dev/null 2>&1 &
cd backend
exec python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
