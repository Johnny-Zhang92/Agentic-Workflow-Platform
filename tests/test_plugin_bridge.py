"""插件桥接：Spec 的 plugin 节点 -> 既有 PluginRuntime。"""

from __future__ import annotations

import asyncio

import pytest

from core.contracts import ArtifactRef, PluginResult, PluginStatus, Stage
from core.plugin_bridge import PluginNode, RunContext, build_plugin_handlers
from core.spec_compiler import SpecCompileError
from core.workflow_spec import EdgeSpec, NodeKind, NodeSpec, WorkflowSpec

SHA = "a" * 64


def _artifact() -> ArtifactRef:
    return ArtifactRef(
        artifact_id="art_1",
        project_id="proj_1",
        artifact_type="idea_audit_report",
        version=1,
        uri="artifact://proj_1/art_1/v1",
        relative_path="proj_1/art_1/v1/report.md",
        sha256=SHA,
        media_type="text/markdown",
        size_bytes=10,
        created_by_plugin="arp.idea",
        created_by_version="1.0.0",
    )


class FakeRuntime:
    def __init__(self, status: PluginStatus = PluginStatus.COMPLETED) -> None:
        self.calls: list[dict] = []
        self.status = status

    def execute(self, **kwargs):
        self.calls.append(kwargs)
        return PluginResult(
            request_id="req_1",
            project_id=kwargs["project_id"],
            run_id=kwargs["run_id"],
            action_id="act_1",
            plugin_id="arp.idea",
            status=self.status,
            summary="idea 核查完成",
            artifacts=[_artifact()],
            error_message=None if self.status is PluginStatus.COMPLETED else "boom",
        )


class FakeRegistry:
    def get(self, plugin_id: str):
        if plugin_id != "arp.idea":
            raise KeyError(plugin_id)
        return object()


def _spec(plugin_id: str | None = "arp.idea") -> WorkflowSpec:
    return WorkflowSpec(
        id="wf.plugin",
        nodes=[
            NodeSpec(
                id="idea",
                kind=NodeKind.PLUGIN,
                plugin_id=plugin_id,
                config={"task": "核查这个想法"},
            )
        ],
        edges=[],
    )


def _context(spec: WorkflowSpec) -> RunContext:
    return RunContext(project_id="proj_1", run_id="wfr_1", spec=spec, input={"idea": "原始想法"})


def test_plugin_node_calls_runtime_and_shapes_output():
    spec = _spec()
    runtime = FakeRuntime()
    handlers = build_plugin_handlers(spec, _context(spec), runtime=runtime, registry=FakeRegistry())
    assert set(handlers) == {"idea"}

    node = spec.nodes[0]
    output = asyncio.run(handlers["idea"]({"idea": "上游想法"}, node))

    assert output["plugin_id"] == "arp.idea"
    assert output["status"] == "COMPLETED"
    assert output["summary"] == "idea 核查完成"
    assert output["artifacts"][0]["artifact_id"] == "art_1"
    # 产物必须序列化成 JSON 原生类型，否则 MAF checkpoint 写不进去
    assert output["artifacts"][0]["status"] == "DRAFT"

    call = runtime.calls[0]
    assert call["project_id"] == "proj_1"
    assert call["run_id"] == "wfr_1"
    assert call["stage"] is Stage.IDEA
    assert call["task_description"] == "核查这个想法"


def test_plugin_node_falls_back_to_message_idea():
    spec = _spec()
    spec.nodes[0].config.clear()
    runtime = FakeRuntime()
    node = PluginNode(spec.nodes[0], _context(spec), runtime, FakeRegistry())

    asyncio.run(node({"idea": "来自输入的想法"}, spec.nodes[0]))
    task = runtime.calls[0]["task_description"]
    assert "来自输入的想法" in task
    assert "原始想法" in task


def test_plugin_node_requires_plugin_id_and_stage():
    spec = _spec(plugin_id=None)
    node = PluginNode(spec.nodes[0], _context(spec), FakeRuntime(), FakeRegistry())
    with pytest.raises(SpecCompileError, match="plugin_id"):
        asyncio.run(node({}, spec.nodes[0]))

    spec = _spec(plugin_id="arp.unknown")
    node = PluginNode(spec.nodes[0], _context(spec), FakeRuntime(), FakeRegistry())
    with pytest.raises(SpecCompileError, match="没有对应的科研阶段"):
        asyncio.run(node({}, spec.nodes[0]))


def test_downstream_task_carries_idea_and_passes_artifacts():
    spec = _spec()
    spec.nodes[0].config.clear()
    runtime = FakeRuntime()
    node = PluginNode(spec.nodes[0], _context(spec), runtime, FakeRegistry())

    upstream = {
        "summary": "上游结论：方向可行",
        "artifacts": [_artifact().model_dump(mode="json")],
    }
    asyncio.run(node(upstream, spec.nodes[0]))

    call = runtime.calls[0]
    assert "原始想法" in call["task_description"]
    assert "上游结论：方向可行" in call["task_description"]
    assert len(call["input_artifacts"]) == 1
    assert call["input_artifacts"][0].artifact_id == "art_1"


def test_plugin_failure_raises_with_message():
    spec = _spec()
    runtime = FakeRuntime(status=PluginStatus.FAILED)
    node = PluginNode(spec.nodes[0], _context(spec), runtime, FakeRegistry())
    with pytest.raises(RuntimeError, match="boom"):
        asyncio.run(node({}, spec.nodes[0]))
