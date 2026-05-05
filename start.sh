#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
BACKEND_HOST="${BACKEND_HOST:-127.0.0.1}"
FRONTEND_HOST="${FRONTEND_HOST:-127.0.0.1}"
VITE_API_BASE="${VITE_API_BASE:-http://${BACKEND_HOST}:${BACKEND_PORT}}"
UV_CACHE_DIR="${UV_CACHE_DIR:-${ROOT_DIR}/.uv-cache}"
LOG_DIR="${LOG_DIR:-${ROOT_DIR}/.dev-logs}"

mkdir -p "$LOG_DIR"

stop_port() {
  local port="$1"
  local pids

  if ! command -v lsof >/dev/null 2>&1; then
    return
  fi

  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN || true)"
  if [[ -n "$pids" ]]; then
    echo "Stopping existing listener(s) on port ${port}: ${pids}"
    kill $pids || true
  fi
}

cleanup() {
  local status=$?

  if [[ -n "${BACKEND_PID:-}" ]]; then
    kill "$BACKEND_PID" 2>/dev/null || true
  fi
  if [[ -n "${FRONTEND_PID:-}" ]]; then
    kill "$FRONTEND_PID" 2>/dev/null || true
  fi

  exit "$status"
}

trap cleanup EXIT INT TERM

stop_port "$BACKEND_PORT"
stop_port "$FRONTEND_PORT"

echo "Starting backend at http://${BACKEND_HOST}:${BACKEND_PORT}"
(
  cd "$ROOT_DIR/backend"
  UV_CACHE_DIR="$UV_CACHE_DIR" uv run --offline --with uvicorn --with fastapi \
    uvicorn app.main:app --host "$BACKEND_HOST" --port "$BACKEND_PORT"
) >"${LOG_DIR}/backend.log" 2>&1 &
BACKEND_PID=$!

echo "Starting frontend at http://${FRONTEND_HOST}:${FRONTEND_PORT}"
(
  cd "$ROOT_DIR/frontend"
  VITE_API_BASE="$VITE_API_BASE" npm run dev -- --host "$FRONTEND_HOST" --port "$FRONTEND_PORT"
) >"${LOG_DIR}/frontend.log" 2>&1 &
FRONTEND_PID=$!

echo "Backend log: ${LOG_DIR}/backend.log"
echo "Frontend log: ${LOG_DIR}/frontend.log"
echo "Press Ctrl+C to stop both servers."

wait "$BACKEND_PID" "$FRONTEND_PID"
