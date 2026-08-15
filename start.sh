#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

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
API_PORT="$PUBLIC_PORT"
UI_PORT="${UI_PORT:-$(read_toml_int ui_internal_port 18501)}"
TOONFLOW_APP_PORT="${TOONFLOW_APP_PORT:-$(read_toml_int toonflow_internal_port 11588)}"
API_LOG="${API_LOG:-/tmp/mpt-api.log}"
UI_LOG="${UI_LOG:-/tmp/mpt-webui.log}"
PID_DIR="${PID_DIR:-/tmp/mpt-pids}"
mkdir -p "$PID_DIR"

echo "=== MoneyPrinterTurbo 一键启动（统一端口 ${PUBLIC_PORT}）==="
echo "项目目录: $ROOT"

free_port() {
  local port="$1"
  local pids
  pids="$(lsof -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "${pids}" ]]; then
    echo "释放端口 ${port}: ${pids}"
    kill ${pids} 2>/dev/null || true
    sleep 1
    pids="$(lsof -t -iTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
    if [[ -n "${pids}" ]]; then
      kill -9 ${pids} 2>/dev/null || true
    fi
  fi
}

free_port "$PUBLIC_PORT"
free_port "$UI_PORT"
free_port "$TOONFLOW_APP_PORT"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN=python
fi

echo "启动官方 Toonflow-app (127.0.0.1:${TOONFLOW_APP_PORT}, 经 :${PUBLIC_PORT}/toonflow-app 反代)..."
if [[ -x "$ROOT/scripts/toonflow-app.sh" ]]; then
  TOONFLOW_APP_PORT="$TOONFLOW_APP_PORT" bash "$ROOT/scripts/toonflow-app.sh" start || {
    echo "警告: Toonflow-app 启动失败，可稍后执行: bash scripts/toonflow-app.sh start"
    echo "日志: ${TOONFLOW_APP_LOG:-/tmp/mpt-toonflow-app.log}"
  }
else
  echo "未找到 scripts/toonflow-app.sh，跳过 upstream Toonflow"
fi

echo "启动 API/网关 (0.0.0.0:${PUBLIC_PORT})..."
nohup "$PYTHON_BIN" -c "import uvicorn; from app.config import config; uvicorn.run('app.asgi:app', host=config.listen_host, port=int('${PUBLIC_PORT}'), log_level='info')" \
  >"$API_LOG" 2>&1 &
echo $! >"$PID_DIR/api.pid"

if command -v streamlit >/dev/null 2>&1; then
  echo "启动 Streamlit WebUI (127.0.0.1:${UI_PORT}, 经 :${PUBLIC_PORT}/webui 反代)..."
  nohup streamlit run webui/Main.py \
    --server.port "$UI_PORT" \
    --server.address 127.0.0.1 \
    --server.baseUrlPath webui \
    --server.headless true \
    --server.enableCORS false \
    --server.enableXsrfProtection false \
    --browser.gatherUsageStats false \
    >"$UI_LOG" 2>&1 &
  echo $! >"$PID_DIR/webui.pid"
else
  echo "未检测到 streamlit，跳过 WebUI。可 pip install streamlit 后重试。"
  : >"$UI_LOG"
fi

echo -n "等待服务就绪"
for i in $(seq 1 40); do
  api_ok=0
  ui_ok=0
  if curl -fsS "http://127.0.0.1:${PUBLIC_PORT}/docs" >/dev/null 2>&1; then api_ok=1; fi
  if [[ -f "$PID_DIR/webui.pid" ]]; then
    if curl -fsS "http://127.0.0.1:${PUBLIC_PORT}/webui/" >/dev/null 2>&1; then ui_ok=1; fi
  else
    ui_ok=1
  fi
  if [[ $api_ok -eq 1 && $ui_ok -eq 1 ]]; then
    echo " ok"
    break
  fi
  echo -n "."
  sleep 1
  if [[ $i -eq 40 ]]; then
    echo " timeout"
    echo "请检查日志: $API_LOG / $UI_LOG"
  fi
done

cat <<MSG

========================================
启动完成（统一对外端口 ${PUBLIC_PORT}）
========================================
门户首页:     http://127.0.0.1:${PUBLIC_PORT}/
Streamlit:    http://127.0.0.1:${PUBLIC_PORT}/webui/
Toonflow嵌入: http://127.0.0.1:${PUBLIC_PORT}/toonflow/
Toonflow直连: http://127.0.0.1:${PUBLIC_PORT}/toonflow-app/
Studio:       http://127.0.0.1:${PUBLIC_PORT}/studio/
API Docs:     http://127.0.0.1:${PUBLIC_PORT}/docs

内部端口（仅本机）:
  Streamlit backend : ${UI_PORT}
  Toonflow backend  : ${TOONFLOW_APP_PORT}

操作帮助文档: docs/novel-to-video-guide.md
接入说明:     docs/toonflow-upstream.md

日志:
  tail -f $API_LOG
  tail -f $UI_LOG

停止 / 重启:
  bash stop.sh
  bash restart.sh
========================================
MSG
