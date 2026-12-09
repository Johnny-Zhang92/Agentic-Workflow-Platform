#!/usr/bin/env bash
# 安装依赖并初始化数据目录。优先使用 uv，其次退回 pip。
set -euo pipefail

cd "$(dirname "$0")/.."

if command -v uv >/dev/null 2>&1; then
  echo "[setup] 使用 uv"
  uv sync --extra dev
  PY="uv run python"
else
  echo "[setup] 未找到 uv，使用 python -m pip"
  python3 -m pip install --user -e ".[dev]"
  PY="python3"
fi

mkdir -p data/artifacts data/state data/logs

if [ ! -f .env ]; then
  cp .env.example .env
  echo "[setup] 已生成 .env，请填入 MODEL_API_KEY"
fi

echo "[setup] 自检"
$PY -m arp_lite.cli doctor || true
