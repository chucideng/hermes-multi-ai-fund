#!/usr/bin/env bash
set -euo pipefail

ROOT="/mnt/e/ai/ai and homework/hermes-multi-ai-fund"
PID_FILE="$ROOT/.fund_dashboard.pid"
LOG_FILE="$ROOT/.fund_dashboard.log"
PORT=8765
REFRESH=1800

port_open() {
  python3 - <<PY >/dev/null 2>&1
import socket
s=socket.socket()
s.settimeout(1.0)
code=s.connect_ex(('127.0.0.1', $PORT))
s.close()
raise SystemExit(0 if code == 0 else 1)
PY
}

is_running() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid=$(cat "$PID_FILE" 2>/dev/null || true)
    if [[ -n "${pid:-}" ]] && kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
  fi
  if port_open; then
    return 0
  fi
  return 1
}

stop_server() {
  if [[ -f "$PID_FILE" ]]; then
    local pid
    pid=$(cat "$PID_FILE" 2>/dev/null || true)
    if [[ -n "${pid:-}" ]]; then
      kill "$pid" 2>/dev/null || true
      sleep 1
      if kill -0 "$pid" 2>/dev/null; then
        kill -9 "$pid" 2>/dev/null || true
      fi
    fi
    rm -f "$PID_FILE"
  fi
  local other
  other=$(ss -ltnp 2>/dev/null | grep ":$PORT " | sed -n 's/.*pid=\([0-9]\+\).*/\1/p' | head -n 1 || true)
  if [[ -n "${other:-}" ]]; then
    kill "$other" 2>/dev/null || true
    sleep 1
    kill -9 "$other" 2>/dev/null || true
    echo stopped
    exit 0
  fi
  if port_open; then
    echo stop_failed
    exit 1
  fi
  echo stopped
}

start_server() {
  if port_open; then
    echo already_running
    exit 0
  fi
  mkdir -p "$ROOT/reports"
  cd "$ROOT"
  : > "$LOG_FILE"
  nohup python3 -u - <<PY >"$LOG_FILE" 2>&1 &
import sys
sys.path.insert(0, 'src')
from app import serve
serve(open_browser=False, refresh_seconds=$REFRESH)
PY
  echo $! > "$PID_FILE"
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    if port_open; then
      echo started
      exit 0
    fi
    sleep 1
  done
  echo failed
  [[ -f "$LOG_FILE" ]] && tail -n 40 "$LOG_FILE"
  exit 1
}

status_server() {
  if port_open; then
    echo running
  else
    echo stopped
  fi
}

case "${1:-toggle}" in
  start)
    start_server
    ;;
  stop)
    stop_server
    ;;
  toggle)
    if is_running; then stop_server; else start_server; fi
    ;;
  status)
    status_server
    ;;
  *)
    echo "usage: $0 [start|stop|toggle|status]"
    exit 1
    ;;
esac
