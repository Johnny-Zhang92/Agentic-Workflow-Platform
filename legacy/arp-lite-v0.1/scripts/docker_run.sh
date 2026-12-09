#!/usr/bin/env bash
# 用镜像跑一次 Mock 闭环。第一个参数会透传给 arp-lite。
set -euo pipefail
cd "$(dirname "$0")/.."

DOCKER="${DOCKER:-docker}"
IMAGE="${IMAGE:-arp-lite:0.1.0}"
CMD=("$@")
if [ ${#CMD[@]} -eq 0 ]; then
  CMD=(pipeline --project-id "docker_demo_$(date +%Y%m%d_%H%M%S)" \
       --mock-modules IDEA,RESEARCH,WRITING,REVIEW)
fi

$DOCKER run --rm \
  --env-file .env \
  -v "$PWD/data:/app/data" \
  "$IMAGE" "${CMD[@]}"
