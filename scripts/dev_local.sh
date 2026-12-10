#!/usr/bin/env sh
# ARP-Lite 本地演示启动（Linux / macOS）：SQLite + Mock 模型
# 前置：python -m pip install -e .
# 用法：sh scripts/dev_local.sh [端口]
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PORT="${1:-8000}"
DATA="${TMPDIR:-/tmp}/arp-demo"
mkdir -p "$DATA/artifacts" "$DATA/uploads" "$DATA/experiments"

export PYTHONPATH="$ROOT"
export DATABASE_URL="sqlite:///$DATA/arp-demo.db"
export ARTIFACT_ROOT="$DATA/artifacts"
export UPLOAD_ROOT="$DATA/uploads"
export EXPERIMENT_ROOT="$DATA/experiments"
export PLUGINS_DIR="$ROOT/plugins"
export CORPUS_DIR="$ROOT/corpus"
export CONFIGS_DIR="$ROOT/configs"
export ARP_HOME="$ROOT"
export ARP_LLM_MODE="${ARP_LLM_MODE:-mock}"
export ARP_GATE_TIMEOUT="${ARP_GATE_TIMEOUT:-300}"

echo "ARP-Lite API -> http://127.0.0.1:$PORT (docs: /docs, health: /healthz)"
echo "SQLite       -> $DATABASE_URL"
echo "LLM mode     -> $ARP_LLM_MODE"

cd "$ROOT"
exec python -m uvicorn apps.api.main:app --host 127.0.0.1 --port "$PORT"
