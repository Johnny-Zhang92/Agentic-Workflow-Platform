"""Workflow Spec Registry：默认模板、登记与查询。"""

from __future__ import annotations

from pathlib import Path

from core.db import make_session_factory
from core.spec_registry import DEMO_SPEC, DEMO_SPECS, SpecRegistry
from core.workflow_spec import NodeKind, WorkflowSpec


def _registry(tmp_path: Path) -> SpecRegistry:
    session_factory = make_session_factory(f"sqlite:///{tmp_path / 'specs.db'}")
    return SpecRegistry(session_factory)


def test_seed_demo_registers_runnable_spec(tmp_path: Path):
    registry = _registry(tmp_path)
    assert registry.list() == []

    registry.seed_demo()
    registry.seed_demo()  # 幂等

    items = registry.list()
    assert len(items) == len(DEMO_SPECS)
    demo = next(item for item in items if item["id"] == DEMO_SPEC["id"])
    assert demo["id"] == DEMO_SPEC["id"]

    spec = WorkflowSpec.model_validate(demo["spec"])
    assert [node.id for node in spec.gates()] == ["gate.plan"]
    assert spec.successors("seed") == ["lit", "method", "risk"]
    assert len(spec.predecessors("merge")) == 3


def test_upsert_creates_and_updates(tmp_path: Path):
    registry = _registry(tmp_path)
    spec = WorkflowSpec(
        id="wf.custom",
        name="自定义",
        nodes=[
            {"id": "a", "kind": NodeKind.AGENT},
            {"id": "b", "kind": NodeKind.GATE},
        ],
        edges=[{"source": "a", "target": "b"}],
    )
    created = registry.upsert(spec)
    assert created["id"] == "wf.custom"
    assert created["version"] == "1.0.0"

    spec.version = "1.1.0"
    updated = registry.upsert(spec)
    assert updated["version"] == "1.1.0"
    assert len(registry.list()) == 1


def test_get_unknown_returns_none(tmp_path: Path):
    assert _registry(tmp_path).get("wf.missing") is None
