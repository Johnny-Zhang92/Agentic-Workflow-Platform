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

    export = client.get(f"/api/v1/projects/{project_id}/export?format=md")
    assert export.status_code == 200, export.text
    assert "artifact" in export.text.lower() or "## " in export.text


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


def test_plugin_actions_endpoint(client: TestClient) -> None:
    data = client.get("/api/v1/plugins/arp.idea/actions").json()
    assert data["plugin_id"] == "arp.idea"
    actions = {item["id"]: item for item in data["actions"]}
    assert actions["start_idea_audit"]["action_kind"] == "start_stage"
    assert actions["start_idea_audit"]["available"] is True

    research = client.get("/api/v1/plugins/arp.research/actions").json()["actions"]
    kinds = {item["action_kind"] for item in research}
    assert {"approve_gate", "start_stage"} <= kinds

    missing = client.get("/api/v1/plugins/arp.unknown/actions")
    assert missing.status_code == 404


def test_pause_and_resume_at_gate(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "pause-test", "idea": "Q-learning bias", "background": ""},
    ).json()
    run = client.post(f"/api/v1/projects/{project['project_id']}/runs").json()
    run_id = run["run_id"]
    _wait_status(client, run_id, {"WAITING_IDEA_APPROVAL"})

    paused = client.post(f"/api/v1/runs/{run_id}/pause")
    assert paused.status_code == 200, paused.text
    assert paused.json()["status"] == "PAUSED"
    assert paused.json()["paused_from"] == "WAITING_IDEA_APPROVAL"

    resumed = client.post(f"/api/v1/runs/{run_id}/resume")
    assert resumed.status_code == 200, resumed.text
    assert resumed.json()["status"] == "WAITING_IDEA_APPROVAL"

    # 恢复后仍可正常审批，且暂停记录已清空
    _approve(client, run_id, "IDEA")
    client.post(f"/api/v1/runs/{run_id}/cancel")


def test_plugin_schema_endpoint(client: TestClient) -> None:
    data = client.get("/api/v1/plugins/arp.idea/schemas/IdeaSubmission")
    assert data.status_code == 200, data.text
    assert "idea" in data.json()["schema"]["properties"]

    missing = client.get("/api/v1/plugins/arp.idea/schemas/NotAThing")
    assert missing.status_code == 404


def test_cancel_stops_run(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "cancel-test", "idea": "Q-learning bias", "background": ""},
    ).json()
    run_id = client.post(f"/api/v1/projects/{project['project_id']}/runs").json()["run_id"]
    _wait_status(client, run_id, {"WAITING_IDEA_APPROVAL"})

    cancelled = client.post(f"/api/v1/runs/{run_id}/cancel")
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"
    time.sleep(1.5)
    assert client.get(f"/api/v1/runs/{run_id}").json()["status"] == "CANCELLED"


def test_upload_and_list(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "upload-test", "idea": "x", "background": ""},
    ).json()
    project_id = project["project_id"]

    uploaded = client.post(
        f"/api/v1/projects/{project_id}/uploads",
        files={"file": ("notes.md", b"# notes\n", "text/markdown")},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = uploaded.json()
    assert body["filename"] == "notes.md"
    assert len(body["sha256"]) == 64

    listing = client.get(f"/api/v1/projects/{project_id}/uploads").json()
    assert listing and listing[0]["upload_id"] == body["upload_id"]


def test_export_requires_artifacts(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "export-empty", "idea": "x", "background": ""},
    ).json()
    project_id = project["project_id"]
    assert client.get(f"/api/v1/projects/{project_id}/export").status_code == 409
    assert client.get(f"/api/v1/projects/{project_id}/export?format=pdf").status_code == 400


def test_retry_requires_retryable_status(client: TestClient) -> None:
    project = client.post(
        "/api/v1/projects",
        json={"name": "retry-guard", "idea": "x", "background": ""},
    ).json()
    run_id = client.post(f"/api/v1/projects/{project['project_id']}/runs").json()["run_id"]
    _wait_status(client, run_id, {"WAITING_IDEA_APPROVAL"})

    rejected = client.post(f"/api/v1/runs/{run_id}/retry")
    assert rejected.status_code == 400, rejected.text
    client.post(f"/api/v1/runs/{run_id}/cancel")