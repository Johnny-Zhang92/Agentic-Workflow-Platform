"""本地调试：启动一次运行并打印状态/事件，定位卡点。"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="arp-debug-"))
os.environ["ARP_LLM_MODE"] = "mock"
os.environ["RUNNER_URL"] = ""
os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/arp.db"
os.environ["ARTIFACT_ROOT"] = str(tmp / "artifacts")
os.environ["EXPERIMENT_ROOT"] = str(tmp / "experiments")
os.environ["ARP_HOME"] = str(Path(__file__).resolve().parent)
os.environ["ARP_GATE_TIMEOUT"] = "30"

from fastapi.testclient import TestClient

from apps.api.main import app

with TestClient(app) as client:
    project = client.post(
        "/api/v1/projects",
        json={"name": "debug", "idea": "maximization bias", "background": "K=10"},
    ).json()
    run = client.post(f"/api/v1/projects/{project['project_id']}/runs").json()
    run_id = run["run_id"]
    print("run:", run_id)
    for step in range(60):
        detail = client.get(f"/api/v1/runs/{run_id}").json()
        events = client.get(f"/api/v1/runs/{run_id}/events").json()
        print(f"[{step:02d}] {detail['status']} stage={detail['current_stage']} err={detail['error'][:120]}")
        if step == 0 or detail["status"].startswith("WAITING") or detail["status"] in {"FAILED_RETRYABLE", "FAILED_TERMINAL", "HUMAN_REVIEW_REQUIRED", "COMPLETED"}:
            for event in events[-6:]:
                print("    ", event["event_type"], event.get("stage"), str(event.get("payload"))[:120])
        if detail["status"] == "WAITING_IDEA_APPROVAL":
            client.post(f"/api/v1/runs/{run_id}/approvals", json={"stage": "IDEA", "decision": "approve"})
        if detail["status"] == "WAITING_RESEARCH_APPROVAL":
            client.post(f"/api/v1/runs/{run_id}/approvals", json={"stage": "RESEARCH", "decision": "approve"})
        if detail["status"] == "FINAL_APPROVAL":
            client.post(f"/api/v1/runs/{run_id}/approvals", json={"stage": "FINAL", "decision": "approve"})
        if detail["status"] in {"COMPLETED", "FAILED_RETRYABLE", "FAILED_TERMINAL", "HUMAN_REVIEW_REQUIRED"}:
            break
        time.sleep(1)
