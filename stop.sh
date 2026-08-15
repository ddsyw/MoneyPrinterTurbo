#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

read_toml_int() {
  local key="$1" default="$2" file="$ROOT/config.toml"
  if [[ -f "$file" ]]; then
    python3 - "$file" "$key" "$default" <<'PY'
import sys, re
path, key, default = sys.argv[1], sys.argv[2], sys.argv[3]
try:
    text = open(path, encoding="utf-8").read()
except Exception:
    print(default); raise SystemExit
m = re.search(rf"^{re.escape(key)}\s*=\s*(\d+)\s*$", text, re.M)
print(m.group(1) if m else default)
PY
  else
    echo "$default"
  fi
}

PUBLIC_PORT="${PORT:-${API_PORT:-$(read_toml_int listen_port 9088)}}"
UI_PORT="${UI_PORT:-$(read_toml_int ui_internal_port 18501)}"
TOONFLOW_APP_PORT="${TOONFLOW_APP_PORT:-$(read_toml_int toonflow_internal_port 11588)}"
PID_DIR="${PID_DIR:-/tmp/mpt-pids}"

echo "=== MoneyPrinterTurbo 停止服务 ==="

stop_pidfile() {
  local f="$1"
  if [[ -f "$f" ]]; then
    local pid
    pid="$(cat "$f" 2>/dev/null || true)"
    if [[ -n "${pid}" ]] && kill -0 "$pid" 2>/dev/null; then
      echo "停止 PID $pid ($f)"
      kill "$pid" 2>/dev/null || true
      sleep 1
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$f"
  fi
}

stop_pidfile "$PID_DIR/api.pid"
stop_pidfile "$PID_DIR/webui.pid"
stop_pidfile "$PID_DIR/toonflow-app.pid"

if [[ -x "$ROOT/scripts/toonflow-app.sh" ]]; then
  bash "$ROOT/scripts/toonflow-app.sh" stop || true
fi

for port in "$PUBLIC_PORT" "$UI_PORT" "$TOONFLOW_APP_PORT"; do
  pids="$(lsof -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${pids}" ]]; then
    echo "释放端口 ${port}: ${pids}"
    kill ${pids} 2>/dev/null || true
    sleep 1
    pids="$(lsof -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
    [[ -n "${pids}" ]] && kill -9 ${pids} 2>/dev/null || true
  fi
done

echo "已停止。"
