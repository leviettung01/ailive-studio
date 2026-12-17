#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [[ ! -f ".env" && -f ".env.example" ]]; then
  cp .env.example .env
fi

if [[ ! -x "backend/.venv/bin/python" ]]; then
  echo "[INFO] Creating backend virtualenv..."
  python3 -m venv backend/.venv
  backend/.venv/bin/pip install --upgrade pip
  backend/.venv/bin/pip install -r backend/requirements.txt
fi

if [[ ! -f "frontend/dist/index.html" ]] && command -v npm >/dev/null 2>&1; then
  echo "[INFO] Building React frontend..."
  (cd frontend && [[ -d node_modules ]] || npm install && npm run build)
fi

echo "[OK] AILive Studio: http://127.0.0.1:8765"
echo "[OK] OBS Stage URL: http://127.0.0.1:8765/stage"
exec backend/.venv/bin/python backend/run.py
