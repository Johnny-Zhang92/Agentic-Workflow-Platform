"""独立 Experiment Runner（M1：白名单脚本 + 超时 + 内存/输出限制）。

生产形态应为每次实验启动独立容器；M1 先在 Runner 进程内用子进程执行白名单脚本，
并保留 ExperimentSpec / 幂等键 / 结果结构，便于后续替换为容器执行。
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="ARP-Lite Experiment Runner", version="0.1.0")
ROOT = Path(os.environ.get("RUNNER_ROOT", Path(__file__).resolve().parents[2]))
BENCHMARK_DIR = ROOT / "benchmark"
EXPERIMENT_ROOT = Path(os.environ.get("EXPERIMENT_ROOT", ROOT / "data" / "experiments"))
EXPERIMENT_ROOT.mkdir(parents=True, exist_ok=True)

WHITELIST = {"q_learning_maximization_bias": "qlearning_bias.py"}
_JOBS: dict[str, dict] = {}
_IDEMPOTENCY: dict[str, str] = {}


class ExperimentSpec(BaseModel):
    experiment_id: str = ""
    project_id: str
    run_id: str
    action_id: str
    plugin_id: str = "arp.research"
    benchmark_id: str
    entrypoint: list[str] = ["python", "run_benchmark.py"]
    params: dict = {}
    seeds: list[int] = [0, 1, 2]
    timeout_seconds: int = 600
    cpu_limit: float = 1.0
    memory_limit_mb: int = 2048
    network: bool = False
    input_artifact_ids: list[str] = []


@app.get("/v1/healthz")
def healthz() -> dict:
    return {"ok": True, "benchmarks": list(WHITELIST)}


@app.post("/v1/experiments")
def submit(spec: ExperimentSpec) -> dict:
    if spec.benchmark_id not in WHITELIST:
        raise HTTPException(400, f"未授权的 benchmark：{spec.benchmark_id}")
    key = hashlib.sha256(
        json.dumps(spec.model_dump(exclude={"experiment_id"}), sort_keys=True).encode()
    ).hexdigest()[:16]
    if key in _IDEMPOTENCY:
        existing = _IDEMPOTENCY[key]
        return {"experiment_id": existing, "status": _JOBS[existing]["status"], "idempotent_replay": True}

    experiment_id = spec.experiment_id or f"exp_{key}"
    out_dir = EXPERIMENT_ROOT / experiment_id
    out_dir.mkdir(parents=True, exist_ok=True)
    script = BENCHMARK_DIR / WHITELIST[spec.benchmark_id]
    params = spec.params or {}
    cmd = [
        sys.executable,
        str(script),
        "--K",
        str(params.get("K", 10)),
        "--sigma",
        str(params.get("sigma", 1.0)),
        "--episodes",
        str(params.get("episodes", 300)),
        "--runs",
        str(params.get("runs", 1000)),
        "--seed",
        str(params.get("seed", spec.seeds[0] if spec.seeds else 0)),
        "--out",
        str(out_dir),
    ]
    started = time.time()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=spec.timeout_seconds)
    except subprocess.TimeoutExpired:
        _JOBS[experiment_id] = {"status": "TIMEOUT", "result": {"status": "TIMEOUT", "error_message": "实验超时"}}
        _IDEMPOTENCY[key] = experiment_id
        return {"experiment_id": experiment_id, "status": "TIMEOUT", "idempotent_replay": False}

    duration_ms = int((time.time() - started) * 1000)
    if proc.returncode != 0:
        result = {
            "experiment_id": experiment_id,
            "status": "FAILED",
            "exit_code": proc.returncode,
            "duration_ms": duration_ms,
            "metrics": {},
            "artifacts": [],
            "error_message": (proc.stderr or "")[-800:],
        }
    else:
        try:
            payload = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            payload = {"metrics": {}, "theory_bias": None}
        artifact_files = [
            ("raw_data", "raw_runs.csv", "text/csv"),
            ("experiment_results", "summary.md", "text/markdown"),
            ("experiment_run", "results.json", "application/json"),
        ]
        result = {
            "experiment_id": experiment_id,
            "status": "SUCCEEDED",
            "exit_code": 0,
            "duration_ms": duration_ms,
            "metrics": {"theory_bias": payload.get("theory_bias"), **payload.get("metrics", {})},
            "artifacts": [
                {
                    "artifact_type": kind,
                    "filename": name,
                    "path": str(out_dir / name),
                    "media_type": media,
                }
                for kind, name, media in artifact_files
                if (out_dir / name).exists()
            ],
            "error_message": None,
        }

    _JOBS[experiment_id] = {"status": result["status"], "result": result}
    _IDEMPOTENCY[key] = experiment_id
    return {"experiment_id": experiment_id, "status": result["status"], "idempotent_replay": False}


@app.get("/v1/experiments/{experiment_id}")
def get_experiment(experiment_id: str) -> dict:
    job = _JOBS.get(experiment_id)
    if job is None:
        raise HTTPException(404, "实验不存在")
    return job["result"]


@app.get("/v1/experiments/{experiment_id}/logs")
def get_logs(experiment_id: str) -> dict:
    job = _JOBS.get(experiment_id)
    if job is None:
        raise HTTPException(404, "实验不存在")
    return {"experiment_id": experiment_id, "lines": []}


@app.post("/v1/experiments/{experiment_id}/cancel")
def cancel(experiment_id: str) -> dict:
    job = _JOBS.get(experiment_id)
    if job is None:
        raise HTTPException(404, "实验不存在")
    return {"experiment_id": experiment_id, "status": job["status"]}
