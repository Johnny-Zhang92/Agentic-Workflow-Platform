"""Experiment Runner 客户端：HTTP 调用独立 Runner；未配置时用进程内实现（M1 冒烟用）。"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx

from core.contracts import ExperimentResult, ExperimentSpec
from core.db import ExperimentRow, utcnow
from core.settings import Settings


def idempotency_key(spec: ExperimentSpec) -> str:
    payload = spec.model_dump(exclude={"experiment_id"})
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    return f"experiment:{spec.project_id}:{spec.run_id}:{spec.action_id}:{spec.benchmark_id}:{digest}"


class RunnerClient:
    def __init__(self, settings: Settings, session_factory) -> None:
        self.settings = settings
        self.session_factory = session_factory

    # ------------------------------------------------------------------ 提交
    def submit(self, spec: ExperimentSpec) -> ExperimentResult:
        key = idempotency_key(spec)
        with self.session_factory() as session:
            existing = session.query(ExperimentRow).filter_by(idempotency_key=key).first()
            if existing and existing.status in {"QUEUED", "RUNNING", "SUCCEEDED"}:
                return ExperimentResult(
                    experiment_id=existing.experiment_id,
                    status=existing.status,  # type: ignore[arg-type]
                    metrics=(existing.result_json or {}).get("metrics", {}),
                    artifacts=(existing.result_json or {}).get("artifacts", []),
                    idempotent_replay=True,
                )
            if existing is None:
                existing = ExperimentRow(
                    experiment_id=spec.experiment_id or "exp_pending",
                    project_id=spec.project_id,
                    run_id=spec.run_id,
                    action_id=spec.action_id,
                    benchmark_id=spec.benchmark_id,
                    idempotency_key=key,
                    status="QUEUED",
                    spec_json=spec.model_dump(),
                    result_json={},
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
                session.add(existing)
                session.flush()
                if not existing.experiment_id or existing.experiment_id == "exp_pending":
                    existing.experiment_id = spec.experiment_id or f"exp_{existing.pk:06d}"
                session.commit()
            experiment_id = existing.experiment_id

        if self.settings.runner_url:
            result = self._remote_run(experiment_id, spec)
        else:
            result = self._inline_run(experiment_id, spec)

        with self.session_factory() as session:
            row = session.query(ExperimentRow).filter_by(experiment_id=experiment_id).first()
            if row:
                row.status = result.status
                row.result_json = result.model_dump()
                row.updated_at = utcnow()
                session.commit()
        return result

    # ------------------------------------------------------------------ 远程
    def _remote_run(self, experiment_id: str, spec: ExperimentSpec) -> ExperimentResult:
        base = self.settings.runner_url.rstrip("/")
        with httpx.Client(timeout=spec.timeout_seconds + 60) as client:
            response = client.post(f"{base}/v1/experiments", json=spec.model_dump())
            response.raise_for_status()
            created = response.json()
            experiment_id = created.get("experiment_id", experiment_id)
            deadline = time.time() + spec.timeout_seconds + 60
            while time.time() < deadline:
                status_resp = client.get(f"{base}/v1/experiments/{experiment_id}")
                status_resp.raise_for_status()
                data = status_resp.json()
                if data["status"] in {"SUCCEEDED", "FAILED", "TIMEOUT"}:
                    return ExperimentResult(**{**data, "experiment_id": experiment_id})
                time.sleep(1.0)
        return ExperimentResult(experiment_id=experiment_id, status="TIMEOUT", error_message="轮询超时")

    # ------------------------------------------------------------------ 进程内
    def _inline_run(self, experiment_id: str, spec: ExperimentSpec) -> ExperimentResult:
        script = Path(__file__).resolve().parents[1] / "benchmark" / "qlearning_bias.py"
        params = spec.params or {}
        out_dir = Path(tempfile.mkdtemp(prefix=f"{experiment_id}_"))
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
            return ExperimentResult(experiment_id=experiment_id, status="TIMEOUT", error_message="实验超时")
        duration_ms = int((time.time() - started) * 1000)
        if proc.returncode != 0:
            return ExperimentResult(
                experiment_id=experiment_id,
                status="FAILED",
                exit_code=proc.returncode,
                duration_ms=duration_ms,
                error_message=(proc.stderr or "")[-800:],
            )
        try:
            payload = json.loads(proc.stdout.strip().splitlines()[-1])
        except Exception:  # noqa: BLE001
            payload = {"metrics": {}, "theory_bias": None}
        artifacts = [
            {
                "artifact_type": "raw_data",
                "filename": "raw_runs.csv",
                "path": str(out_dir / "raw_runs.csv"),
                "media_type": "text/csv",
            },
            {
                "artifact_type": "experiment_results",
                "filename": "summary.md",
                "path": str(out_dir / "summary.md"),
                "media_type": "text/markdown",
            },
            {
                "artifact_type": "experiment_run",
                "filename": "results.json",
                "path": str(out_dir / "results.json"),
                "media_type": "application/json",
            },
        ]
        return ExperimentResult(
            experiment_id=experiment_id,
            status="SUCCEEDED",
            exit_code=0,
            duration_ms=duration_ms,
            metrics={"theory_bias": payload.get("theory_bias"), **payload.get("metrics", {})},
            artifacts=[a for a in artifacts if Path(a["path"]).exists()],
        )
