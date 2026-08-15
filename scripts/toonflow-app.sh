#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP_DIR="${TOONFLOW_APP_DIR:-$ROOT/vendor/toonflow-app}"
PORT="${TOONFLOW_APP_PORT:-11588}"
LOG="${TOONFLOW_APP_LOG:-/tmp/mpt-toonflow-app.log}"
PID_DIR="${PID_DIR:-/tmp/mpt-pids}"
PID_FILE="$PID_DIR/toonflow-app.pid"
mkdir -p "$PID_DIR"

cd "$ROOT"

die() { echo "ERROR: $*" >&2; exit 1; }
need_dir() { [[ -d "$APP_DIR" ]] || die "missing $APP_DIR (vendor copy of Toonflow-app)"; }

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

ensure_node() {
  command -v node >/dev/null 2>&1 || die "需要 Node.js >= 18"
  command -v yarn >/dev/null 2>&1 || command -v npm >/dev/null 2>&1 || die "需要 yarn 或 npm"
}

install_deps() {
  need_dir
  ensure_node
  cd "$APP_DIR"
  if [[ -d node_modules/express && -d node_modules/tsx ]]; then
    echo "依赖已存在，跳过安装（强制重装: $0 install --force）"
    return 0
  fi
  echo "安装 Toonflow-app 依赖（安装时临时剥离 Electron，不改上游功能代码）…"
  # Keep original package.json on disk; install from a stripped temp copy approach:
  # backup -> strip -> install -> restore original package.json
  cp package.json package.json.mpt-backup
  node "$ROOT/scripts/strip-toonflow-deps.js"
  set +e
  if command -v yarn >/dev/null 2>&1; then
    yarn install --ignore-engines
    rc=$?
  else
    npm install --legacy-peer-deps
    rc=$?
  fi
  set -e
  mv -f package.json.mpt-backup package.json
  if [[ $rc -ne 0 ]]; then
    die "依赖安装失败 (exit $rc)"
  fi
  echo "依赖安装完成"
}

start() {
  need_dir
  ensure_node
  install_deps
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "Toonflow-app 已在运行 PID=$(cat "$PID_FILE") port=$PORT"
    return 0
  fi
  free_port "$PORT"
  cd "$APP_DIR"
  [[ -f src/app.ts ]] || die "missing src/app.ts — only source start is allowed"
  [[ -d node_modules/tsx || -x node_modules/.bin/tsx ]] || die "missing tsx — run: $0 install"
  if [[ -f "$ROOT/scripts/verify-toonflow-fixes.js" ]]; then
    node "$ROOT/scripts/verify-toonflow-fixes.js" || die "Toonflow fix verification failed — refuse to start"
  fi
  # disable broken packaged bundle so it cannot be started by mistake
  if [[ -f data/serve/app.js ]]; then
    if [[ ! -f data/serve/app.js.disabled ]]; then
      mv -f data/serve/app.js data/serve/app.js.disabled
    else
      rm -f data/serve/app.js
    fi
  fi
  export NODE_ENV="${NODE_ENV:-dev}"
  export PORT="$PORT"
  export TOONFLOW_PORT="$PORT"
  echo "启动 Toonflow-app (source) @ 127.0.0.1:${PORT} ..."
  nohup npx tsx src/app.ts >"$LOG" 2>&1 &
  echo $! >"$PID_FILE"
  echo -n "等待 Toonflow-app"
  for i in $(seq 1 60); do
    if curl -fsS -m 3 "http://127.0.0.1:${PORT}/atelier-skin.css" >/dev/null 2>&1; then
      # prefer the actual listen PID for stop reliability (nodemon/yarn parent may exit)
      lp="$(lsof -t -iTCP:${PORT} -sTCP:LISTEN 2>/dev/null | head -n 1 || true)"
      if [[ -n "${lp}" ]]; then echo "$lp" >"$PID_FILE"; fi
      echo " ok"
      echo "URL: http://127.0.0.1:${PORT}/"
      echo "Embed: http://127.0.0.1:8080/toonflow/"
      echo "Log: $LOG"
      return 0
    fi
    echo -n "."
    sleep 1
  done
  echo " timeout — 见 $LOG"
  return 1
}

stop() {
  if [[ -f "$PID_FILE" ]]; then
    pid="$(cat "$PID_FILE" || true)"
    if [[ -n "${pid}" ]]; then
      echo "停止 Toonflow-app PID=$pid"
      kill "$pid" 2>/dev/null || true
      sleep 1
      kill -9 "$pid" 2>/dev/null || true
    fi
    rm -f "$PID_FILE"
  fi
  free_port "$PORT"
  echo "Toonflow-app 已停止"
}

status() {
  if [[ -f "$PID_FILE" ]] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
    echo "running pid=$(cat "$PID_FILE") port=$PORT"
    curl -fsS -m 3 -o /dev/null -w "http %{http_code}\n" "http://127.0.0.1:${PORT}/atelier-skin.css" || true
  else
    echo "stopped"
  fi
}

cmd="${1:-}"
case "$cmd" in
  start) start ;;
  stop) stop ;;
  restart) stop; start ;;
  status) status ;;
  install)
    if [[ "${2:-}" == "--force" ]]; then rm -rf "$APP_DIR/node_modules"; fi
    install_deps
    ;;
  *)
    cat <<MSG
Usage: $0 {start|stop|restart|status|install}
  TOONFLOW_APP_PORT=11588
  TOONFLOW_APP_DIR=$APP_DIR
  log: $LOG
MSG
    exit 1
    ;;
esac
