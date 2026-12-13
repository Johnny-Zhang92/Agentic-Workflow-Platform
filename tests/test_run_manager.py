"""Run Manager：门禁暂停、审批恢复、驳回与事件。"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from core.db import make_session_factory
from core.events import EventBus
from core.runs import RunManagerError, WorkflowRunManager
from core.spec_compiler import GateRejected
from core.workflow_spec import EdgeSpec, NodeKind, NodeSpec, WorkflowSpec

GATE_ID = "gate.approve"


def _spec() -> WorkflowSpec:
    return WorkflowSpec(
        id="wf.gated",
        name="带门禁的工作流",
        nodes=[
            NodeSpec(id="draft", kind=NodeKind.AGENT),
            NodeSpec(id=GATE_ID, kind=NodeKind.GATE, title="确认方案", config={"prompt": "方案是否可以执行？"}),
            NodeSpec(id="finish", kind=NodeKind.AGENT),
        ],
        edges=[EdgeSpec(source="draft", target=GATE_ID), EdgeSpec(source=GATE_ID, target="finish")],
    )


def _handlers(spec: WorkflowSpec, _context=None) -> dict:
    async def draft(message: dict, node: NodeSpec) -> dict:
        return {"plan": "最小实验：两阶段 MDP"}

    async def finish(message: dict, node: NodeSpec) -> dict:
        return {"done": True, "approved": message.get("approved"), "plan": message.get("plan")}

    return {"draft": draft, "finish": finish}


def _manager(state_dir: Path) -> tuple[WorkflowRunManager, EventBus]:
    session_factory = make_session_factory(f"sqlite:///{state_dir / 'runs.db'}")
    events = EventBus(session_factory)
    manager = WorkflowRunManager(
        session_factory,
        events,
        checkpoint_root=state_dir / "checkpoints",
        handlers_for=_handlers,
    )
    return manager, events


def _wait_status(manager: WorkflowRunManager, run_id: str, wanted: set[str], timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    snapshot: dict = {}
    while time.time() < deadline:
        snapshot = manager.get(run_id) or {}
        if snapshot.get("status") in wanted:
            return snapshot
        time.sleep(0.05)
    raise AssertionError(f"等待状态 {wanted} 超时，当前 {snapshot.get('status')}：{snapshot}")


def test_gate_pauses_run_then_resume_completes(tmp_path: Path):
    manager, events = _manager(tmp_path)
    run = manager.start("proj_demo", _spec(), {})

    waiting = _wait_status(manager, run["run_id"], {"WAITING_APPROVAL"})
    assert waiting["pending"][0]["request_id"] == GATE_ID
    assert waiting["pending"][0]["prompt"] == "方案是否可以执行？"
    assert waiting["checkpoint_id"], "门禁运行必须留下 checkpoint"

    manager.approve(run["run_id"], GATE_ID, True)
    done = _wait_status(manager, run["run_id"], {"COMPLETED"})

    assert done["output"]["done"] is True
    assert done["output"]["approved"] is True
    assert done["output"]["plan"] == "最小实验：两阶段 MDP"

    kinds = [row["event_type"] for row in events.list_for_run(run["run_id"])]
    assert "run.started" in kinds
    assert "stage.started" in kinds
    assert "approval.required" in kinds
    assert "approval.resolved" in kinds
    assert "run.completed" in kinds


def test_gate_rejection_marks_run_rejected(tmp_path: Path):
    manager, events = _manager(tmp_path)
    run = manager.start("proj_demo", _spec(), {})
    _wait_status(manager, run["run_id"], {"WAITING_APPROVAL"})

    manager.approve(run["run_id"], GATE_ID, False)
    rejected = _wait_status(manager, run["run_id"], {"REJECTED"})
    assert GATE_ID in rejected["error"]

    kinds = [row["event_type"] for row in events.list_for_run(run["run_id"])]
    assert "run.failed" in kinds


def test_approve_requires_waiting_state_and_known_request(tmp_path: Path):
    manager, _ = _manager(tmp_path)
    run = manager.start("proj_demo", _spec(), {})
    _wait_status(manager, run["run_id"], {"WAITING_APPROVAL"})

    with pytest.raises(RunManagerError, match="没有待处理"):
        manager.approve(run["run_id"], "gate.unknown", True)

    manager.approve(run["run_id"], GATE_ID, True)
    _wait_status(manager, run["run_id"], {"COMPLETED"})

    with pytest.raises(RunManagerError, match="不在等待审批"):
        manager.approve(run["run_id"], GATE_ID, True)


def test_gate_without_handler_is_allowed():
    from core.spec_compiler import compile_workflow

    spec = _spec()
    workflow = compile_workflow(spec, {"draft": lambda message, node: {"plan": "x"}, "finish": lambda m, n: {"ok": 1}})
    assert workflow is not None  # 门禁不需要 handler


def test_gate_rejected_is_a_runtime_error():
    assert issubclass(GateRejected, RuntimeError)


class _FakeArtifactStore:
    def __init__(self) -> None:
        self.written: list[dict] = []

    def put_text(self, **kwargs):
        from types import SimpleNamespace

        self.written.append(kwargs)
        return SimpleNamespace(
            artifact_id=f"art_fake{len(self.written)}",
            artifact_type=kwargs["artifact_type"],
            version=1,
        )


def test_node_with_artifact_config_writes_artifact(tmp_path: Path):
    store = _FakeArtifactStore()
    session_factory = make_session_factory(f"sqlite:///{tmp_path / 'art.db'}")
    events = EventBus(session_factory)
    manager = WorkflowRunManager(
        session_factory,
        events,
        checkpoint_root=tmp_path / "checkpoints",
        handlers_for=_handlers,
        artifact_store=store,
    )

    spec = WorkflowSpec(
        id="wf.artifact",
        nodes=[
            NodeSpec(id="draft", kind=NodeKind.AGENT),
            NodeSpec(
                id="write",
                kind=NodeKind.AGENT,
                title="写简报",
                config={"artifact": {"type": "idea_brief", "filename": "idea-brief.md"}},
            ),
        ],
        edges=[EdgeSpec(source="draft", target="write")],
    )

    def handlers(_spec: WorkflowSpec, _ctx=None) -> dict:
        async def draft(message: dict, node: NodeSpec) -> dict:
            return {"plan": "x"}

        async def write(message: dict, node: NodeSpec) -> dict:
            return {"text": "这是一份简报正文。"}

        return {"draft": draft, "write": write}

    manager.handlers_for = handlers
    run = manager.start("proj_art", spec, {})
    done = _wait_status(manager, run["run_id"], {"COMPLETED"})

    assert done["status"] == "COMPLETED"
    assert len(store.written) == 1
    written = store.written[0]
    assert written["artifact_type"] == "idea_brief"
    assert written["filename"] == "idea-brief.md"
    assert "## 内容" in written["content"]
    assert "这是一份简报正文。" in written["content"]
    assert written["plugin_id"] == "arp.workflow"

    rows = events.list_for_run(run["run_id"])
    created = [row for row in rows if row["event_type"] == "artifact.created"]
    assert created and created[0]["payload"]["artifact_id"] == "art_fake1"

    # 节点结果不该进事件流
    completed = [row for row in rows if row["event_type"] == "stage.completed"]
    assert completed and all("result" not in row["payload"] for row in completed)
