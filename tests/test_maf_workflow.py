"""MAF 多 Agent 工作流：三路并行 + 汇总产物。"""

from __future__ import annotations

import time

from core.artifact_store import ArtifactStore
from core.db import make_session_factory
from core.events import EventBus
from core.maf_workflow import MafIdeaWorkflow
from core.settings import get_settings

DELAY = 0.4


class SlowGateway:
    """每个 Agent 调用都阻塞 DELAY 秒，用来判断是否真的并行。"""

    def complete(self, prompt: str, *, system: str = "", json_mode: bool = False) -> str:
        time.sleep(DELAY)
        if "综合执笔人" in system:
            return (
                "## 研究定位\n这是测试用的研究定位。\n\n"
                "## 综合建议\n这是测试用的综合建议。\n\n"
                "## 下一步实验计划\n1. 第一步\n2. 第二步\n3. 第三步\n"
            )
        return f"并行意见（{system[:10]}）"


def _build():
    settings = get_settings()
    session_factory = make_session_factory(settings.database_url)
    workflow = MafIdeaWorkflow(
        session_factory=session_factory,
        events=EventBus(session_factory),
        artifact_store=ArtifactStore(settings, session_factory),
        gateway=SlowGateway(),
        model_name="test",
    )
    return workflow, session_factory


def _wait(workflow, run_id: str, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        snapshot = workflow.snapshot(run_id) or {}
        if snapshot.get("status") != "RUNNING":
            return snapshot
        time.sleep(0.05)
    return workflow.snapshot(run_id) or {}


def test_three_agents_run_in_parallel_then_synthesize():
    workflow, session_factory = _build()
    run = workflow.start("proj_maf_parallel", "验证多智能体并行协作", "单元测试")
    run_id = run["maf_run_id"]

    snapshot = _wait(workflow, run_id)
    assert snapshot["status"] == "COMPLETED", snapshot.get("error")
    assert snapshot["artifact_id"], "工作流必须产出 artifact"

    parallel = [agent for agent in snapshot["agents"] if agent["role"] != "synthesis"]
    synthesis = [agent for agent in snapshot["agents"] if agent["role"] == "synthesis"]
    assert len(parallel) == 3, "至少三个专业 Agent"
    assert len(synthesis) == 1
    assert all(agent["status"] == "COMPLETED" for agent in snapshot["agents"])

    events = EventBus(session_factory).list_for_run(run_id)
    completed = next(item for item in events if item["event_type"] == "stage.completed")
    wall_ms = completed["payload"]["wall_ms"]
    serial_ms = sum(agent["latency_ms"] for agent in parallel)
    assert serial_ms > 3 * DELAY * 1000 * 0.8
    assert wall_ms < serial_ms * 0.8, f"未并行：wall={wall_ms} serial={serial_ms}"

    # 三个 Agent 都曾在同一阶段处于 RUNNING（并行协作的前置条件）
    running = {
        item["agent_id"]
        for item in events
        if item["event_type"] == "agent.status" and item["payload"].get("status") == "RUNNING"
        and item["agent_id"] != "agent.synthesis"
    }
    assert len(running) == 3

    store = ArtifactStore(get_settings(), session_factory)
    row = store.get_meta(snapshot["artifact_id"])
    text = store.read_text(row)
    assert row.artifact_type == "idea_brief"
    for heading in ("## 研究定位", "## 综合建议", "## 下一步实验计划", "## 并行意见存档"):
        assert heading in text
    assert "验证多智能体并行协作" in text
