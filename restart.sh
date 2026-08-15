#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "=== MoneyPrinterTurbo 重启服务 ==="
bash "$ROOT/stop.sh" || echo "警告: stop.sh 返回非零，继续尝试启动..."
echo
bash "$ROOT/start.sh"
