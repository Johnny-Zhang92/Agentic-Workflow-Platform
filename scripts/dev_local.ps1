# ARP-Lite 本地演示启动（SQLite + Mock 模型）
#
# 前置：在仓库根目录执行过 `python -m pip install -e .`（或 pip install fastapi uvicorn
#       sqlalchemy pydantic pyyaml httpx python-multipart psycopg[binary]）。
# 用法：pwsh -File scripts/dev_local.ps1
#       pwsh -File scripts/dev_local.ps1 -Port 8001
#
# 图形界面另开一个终端：
#   cd apps/web; pnpm install; pnpm dev     # http://127.0.0.1:5173（已代理 /api 到 8000）

param([int]$Port = 8000, [string]$Python = "python")

$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$data = Join-Path $env:TEMP "arp-demo"

New-Item -ItemType Directory -Force -Path $data, "$data\artifacts", "$data\uploads", "$data\experiments" | Out-Null

$env:PYTHONPATH = $repo
$env:DATABASE_URL = "sqlite:///$($data -replace '\\', '/')/arp-demo.db"
$env:ARTIFACT_ROOT = "$data\artifacts"
$env:UPLOAD_ROOT = "$data\uploads"
$env:EXPERIMENT_ROOT = "$data\experiments"
$env:PLUGINS_DIR = "$repo\plugins"
$env:CORPUS_DIR = "$repo\corpus"
$env:CONFIGS_DIR = "$repo\configs"
$env:ARP_HOME = $repo
$env:ARP_LLM_MODE = if ($env:ARP_LLM_MODE) { $env:ARP_LLM_MODE } else { "mock" }
$env:ARP_GATE_TIMEOUT = if ($env:ARP_GATE_TIMEOUT) { $env:ARP_GATE_TIMEOUT } else { "300" }

Write-Host "ARP-Lite API  -> http://127.0.0.1:$Port  (docs: /docs, health: /healthz)"
Write-Host "SQLite        -> $env:DATABASE_URL"
Write-Host "LLM mode      -> $env:ARP_LLM_MODE"
Write-Host ""

Push-Location $repo
try {
    & $Python -m uvicorn apps.api.main:app --host 127.0.0.1 --port $Port
} finally {
    Pop-Location
}
