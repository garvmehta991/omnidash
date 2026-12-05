#!/usr/bin/env bash
# OmniDash v2 Development Runner
set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="$PROJECT_ROOT"

echo "=== Starting OmniDash v2 Development Servers ==="

cleanup() {
  echo ""
  echo "Shutting down v2 servers..."
  kill $(jobs -p) 2>/dev/null || true
  exit 0
}
trap cleanup SIGINT SIGTERM EXIT

# Optional --remote flag exposes Vite dev UI over Tailscale (100.110.99.78) for Windows dev
VITE_HOST="127.0.0.1"
if [[ "${1:-}" == "--remote" || "${1:-}" == "--tailscale" ]]; then
  VITE_HOST="100.110.99.78"
fi

# 1. Start FastAPI ASGI Backend (port 5001, always localhost behind Vite proxy)
echo "[1/2] Starting FastAPI ASGI backend on http://127.0.0.1:5001 ..."
"$PROJECT_ROOT/venv/bin/uvicorn" v2.asgi:app --host 127.0.0.1 --port 5001 --reload &

# 2. Start Vite Frontend (port 5173)
echo "[2/2] Starting Vite Frontend on http://$VITE_HOST:5173 ..."
(cd "$PROJECT_ROOT/v2/frontend" && npm run dev -- --host "$VITE_HOST") &

wait
