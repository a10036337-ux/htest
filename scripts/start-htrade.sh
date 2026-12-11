#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

# Start FastAPI only when its health endpoint is unavailable.
if ! curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
  nohup python3 -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 \
    > /tmp/htrade-api.log 2>&1 < /dev/null &
fi

# The professional React/Vite UI owns port 8501.
if [ -d frontend/node_modules ] && ! curl -fsS http://127.0.0.1:8501/ >/dev/null 2>&1; then
  nohup npm --prefix frontend run dev -- --host 0.0.0.0 --port 8501 \
    > /tmp/htrade-frontend.log 2>&1 < /dev/null &
fi
