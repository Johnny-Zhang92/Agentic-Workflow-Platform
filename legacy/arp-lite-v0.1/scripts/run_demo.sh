#!/usr/bin/env bash
# 三件事：环境自检 + Mock 闭环验收 + Benchmark 跑分
set -euo pipefail

cd "$(dirname "$0")/.."
PY="${PY:-python3 -m}"

echo "== 1/3 自检（含真实模型探测）"
$PY arp_lite.cli doctor --with-model

echo "== 2/3 四模块 Mock 闭环（含 Revision 回退）"
$PY arp_lite.cli pipeline --project-id "demo_$(date +%Y%m%d_%H%M%S)" \
  --mock-modules IDEA,RESEARCH,WRITING,REVIEW

echo "== 3/3 Benchmark"
$PY arp_lite.cli benchmark run --algorithm double_q_learning --steps 3000 --seeds 0,1,2

echo "全部完成。产物在 data/artifacts，事件在 data/state。"
