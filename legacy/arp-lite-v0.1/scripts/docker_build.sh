#!/usr/bin/env bash
# 构建镜像并跑一次自检；需要当前用户在 docker 组，或使用 sudo。
set -euo pipefail
cd "$(dirname "$0")/.."

DOCKER="${DOCKER:-docker}"
IMAGE="${IMAGE:-arp-lite:0.1.0}"

echo "[docker] build $IMAGE"
$DOCKER build -t "$IMAGE" .

echo "[docker] 构建完成，运行 doctor"
$DOCKER run --rm --env-file .env -v "$PWD/data:/app/data" "$IMAGE" doctor
