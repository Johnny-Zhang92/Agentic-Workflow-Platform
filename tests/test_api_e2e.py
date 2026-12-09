from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="module")
def client():
    from apps.api.main import app

    with TestClient(app) as test_client:
        yield test_client


def _wait_status(client: TestClient, run_id: str, targets: set[str], timeout: float = 120) -> str:
    deadline = time.time() + timeout
    status = ""
    while time.time() < deadline:
        response = client.get(f"/api/v1/runs/{run_id}")
        assert response.status_code == 200, response.text
        status = response.json()["status"]
        if status in targets:
            return status
        time.sleep(0.5)
    raise AssertionError(f"等待状态超时，最后状态 {status}")


def _approve(client: TestClient, run_id: str, stage: str) -> None:
    response = client.post(
        f"/api/v1/runs/{run_id}/approvals",
        json={"stage": stage, "decision": "approve", "note": "e2e"},
    )
    assert response.status_code == 200, response.text


def test_plugins_registered(client: TestClient) -> None:
    data = client.get("/api/v1/plugins").json()
    ids = {item["plugin_id"] for item in data["plugins"]}
    assert ids == {"arp.idea", "arp.research", "arp.writing", "arp.review"}
    assert data["invalid"] == {}


def test_full_research_loop(client: TestClient) -> None:
    created = client.post(
        "/api/v1/projects",
        json={
            "name": "e2e-maximization-bias",
            "idea": "在动作价值估计存在随机误差时，最大值运算会产生多大正偏差？",
            "background": "两阶段 MDP，K=10，sigma=1.0",
        },
    )
    assert created.status_code == 200, created.text
    project_id = created.json()["project_id"]

    started = client.post(f"/api/v1/projects/{project_id}/runs")
    assert started.status_code == 200, started.text
    run_id = started.json()["run_id"]

    assert _wait_status(client, run_id, {"WAITING_IDEA_APPROVAL"}) == "WAITING_IDEA_APPROVAL"
    _approve(client, run_id, "IDEA")

    assert _wait_status(client, run_id, {"WAITING_RESEARCH_APPROVAL"}) == "WAITING_RESEARCH_APPROVAL"
    _approve(client, run_id, "RESEARCH")

    status = _wait_status(client, run_id, {"FINAL_APPROVAL", "HUMAN_REVIEW_REQUIRED"})
    if status == "FINAL_APPROVAL":
        _approve(client, run_id, "FINAL")
        assert _wait_status(client, run_id, {"COMPLETED"}) == "COMPLETED"

    run = client.get(f"/api/v1/runs/{run_id}").json()
    assert run["artifact_count"] > 0
    artifacts = client.get(f"/api/v1/projects/{project_id}/artifacts").json()
    types = {item["artifact_type"] for item in artifacts}
    assert {"idea_audit_report", "research_proposal", "manuscript", "review_decision"} <= types

    revisions = client.get(f"/api/v1/revisions?project_id={project_id}").json()
    assert revisions, "至少产生一次 revision 任务"
    assert all(item["target_plugin_id"] in {"arp.idea", "arp.research", "arp.writing"} for item in revisions)

    events = client.get(f"/api/v1/runs/{run_id}/events").json()
    types_seen = {item["event_type"] for item in events}
    assert {"stage.started", "stage.completed", "approval.required"} <= types_seen


def test_artifact_content_and_versions(client: TestClient) -> None:
    projects = client.get("/api/v1/projects").json()
    project_id = projects[0]["project_id"]
    artifacts = client.get(f"/api/v1/projects/{project_id}/artifacts").json()
    target = next(item for item in artifacts if item["artifact_type"] == "manuscript")
    detail = client.get(f"/api/v1/artifacts/{target['artifact_id']}").json()
    assert detail["content"]
    versions = client.get(f"/api/v1/artifacts/{target['artifact_id']}/versions").json()
    assert len(versions) >= 1


def test_artifact_edit_creates_new_version(client: TestClient) -> None:
    projects = client.get("/api/v1/projects").json()
    project_id = projects[0]["project_id"]
    artifacts = client.get(f"/api/v1/projects/{project_id}/artifacts").json()
    manuscript = next(item for item in artifacts if item["artifact_type"] == "manuscript")
    detail = client.get(f"/api/v1/artifacts/{manuscript['artifact_id']}").json()
    original_version = detail["version"]

    edited = client.patch(
        f"/api/v1/artifacts/{manuscript['artifact_id']}",
        json={"content": detail["content"] + "\n\n## User Note\n人工补充的说明。", "note": "e2e 编辑"},
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["version"] == original_version + 1
    assert edited.json()["created_by_plugin"] == "arp.user"

    versions = client.get(f"/api/v1/artifacts/{manuscript['artifact_id']}/versions").json()
    assert len(versions) >= original_version + 1


def test_artifact_section_rewrite(client: TestClient) -> None:
    projects = client.get("/api/v1/projects").json()
    project_id = projects[0]["project_id"]
    artifacts = client.get(f"/api/v1/projects/{project_id}/artifacts").json()
    manuscript = next(item for item in artifacts if item["artifact_type"] == "manuscript")
    detail = client.get(f"/api/v1/artifacts/{manuscript['artifact_id']}").json()
    sections = [line[3:].strip() for line in detail["content"].splitlines() if line.startswith("## ")]
    assert sections, "稿件应包含二级标题"
    response = client.post(
        f"/api/v1/artifacts/{manuscript['artifact_id']}/rewrite",
        json={"section": sections[0], "instruction": "让这一节更简洁"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] > detail["version"]
    assert data["section"] == sections[0]


def test_plugin_disable_enable_and_reload(client: TestClient) -> None:
    disabled = client.post("/api/v1/plugins/arp.review/disable")
    assert disabled.status_code == 200, disabled.text
    listing = client.get("/api/v1/plugins").json()
    item = next(p for p in listing["plugins"] if p["plugin_id"] == "arp.review")
    assert item["enabled"] is False

    enabled = client.post("/api/v1/plugins/arp.review/enable")
    assert enabled.status_code == 200, enabled.text
    listing = client.get("/api/v1/plugins").json()
    item = next(p for p in listing["plugins"] if p["plugin_id"] == "arp.review")
    assert item["enabled"] is True

    reloaded = client.post("/api/v1/plugins/arp.review/reload")
    assert reloaded.status_code == 200, reloaded.text
    assert reloaded.json()["version"]