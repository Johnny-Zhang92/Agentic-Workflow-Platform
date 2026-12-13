"""Spec -> MAF Workflow 编译：顺序、并行、汇合与产品事件上报。"""

from __future__ import annotations

import asyncio
import time
from enum import Enum

import pytest

from core.spec_compiler import SpecCompileError, compile_workflow
from core.workflow_spec import EdgeSpec, NodeKind, NodeSpec, WorkflowSpec


def _spec(nodes: list[str], edges: list[tuple[str, str]], *, kinds: dict[str, NodeKind] | None = None) -> WorkflowSpec:
    return WorkflowSpec(
        id="wf.test",
        nodes=[NodeSpec(id=name, kind=(kinds or {}).get(name, NodeKind.AGENT), title=name) for name in nodes],
        edges=[EdgeSpec(source=source, target=target) for source, target in edges],
    )


def test_linear_chain_runs_in_order_and_reports_nodes():
    order: list[str] = []
    trace: list[dict] = []

    def make(name: str):
        async def handler(message: dict, node: NodeSpec) -> dict:
            order.append(name)
            return {"seen": [*message.get("seen", []), name]}

        return handler

    spec = _spec(["a", "b", "c"], [("a", "b"), ("b", "c")])
    workflow = compile_workflow(spec, {name: make(name) for name in ("a", "b", "c")}, sink=trace.append)

    result = asyncio.run(workflow.run({"seen": []}))

    assert order == ["a", "b", "c"]
    assert result.get_outputs() == [{"seen": ["a", "b", "c"]}]

    started = [event["node_id"] for event in trace if event["type"] == "node.started"]
    completed = [event["node_id"] for event in trace if event["type"] == "node.completed"]
    assert started == ["a", "b", "c"]
    assert completed == ["a", "b", "c"]


def test_fanout_runs_in_parallel_and_fanin_sees_all_inputs():
    seen_inputs: list[int] = []
    trace: list[dict] = []

    async def seed(message: dict, node: NodeSpec) -> dict:
        return {"value": message["value"]}

    async def worker(message: dict, node: NodeSpec) -> dict:
        await asyncio.sleep(0.15)
        return {"branch": node.id, "value": message["value"]}

    async def merge(message: dict, node: NodeSpec) -> dict:
        inputs = message["inputs"]
        seen_inputs.append(len(inputs))
        return {"merged": sorted(item["branch"] for item in inputs)}

    spec = _spec(
        ["seed", "x", "y", "z", "merge"],
        [("seed", "x"), ("seed", "y"), ("seed", "z"), ("x", "merge"), ("y", "merge"), ("z", "merge")],
        kinds={"merge": NodeKind.FANIN},
    )
    handlers = {"seed": seed, "x": worker, "y": worker, "z": worker, "merge": merge}
    workflow = compile_workflow(spec, handlers, sink=trace.append)

    started = time.perf_counter()
    result = asyncio.run(workflow.run({"value": 1}))
    elapsed = time.perf_counter() - started

    assert seen_inputs == [3]
    assert result.get_outputs() == [{"merged": ["x", "y", "z"]}]
    # 三路各 150 ms：并行应显著小于串行 450 ms
    assert elapsed < 0.40, f"未并行：{elapsed:.3f}s"

    # 上报覆盖每个节点，含 fan-in 的输入数量
    merge_events = [event for event in trace if event["node_id"] == "merge" and event["type"] == "node.started"]
    assert merge_events and merge_events[0]["inputs"] == 3


def test_missing_handler_fails_at_compile_time():
    spec = _spec(["a", "b"], [("a", "b")])
    with pytest.raises(SpecCompileError, match="缺少 handler"):
        compile_workflow(spec, {"a": lambda message, node: None})


def test_non_json_safe_output_is_rejected():
    """MAF checkpoint 用 pickle + 类型白名单，非 JSON 类型会让 checkpoint 静默失败。"""

    class Color(str, Enum):
        RED = "red"

    async def bad(message: dict, node: NodeSpec) -> dict:
        return {"color": Color.RED, "when": object()}

    async def ok(message: dict, node: NodeSpec) -> dict:
        return {"ok": True}

    spec = _spec(["a", "b"], [("a", "b")])
    workflow = compile_workflow(spec, {"a": bad, "b": ok})

    with pytest.raises(Exception) as excinfo:
        asyncio.run(workflow.run({}))
    assert "JSON-safe" in str(excinfo.value)


def test_handler_error_emits_node_failed_and_propagates():
    trace: list[dict] = []

    async def boom(message: dict, node: NodeSpec) -> dict:
        raise RuntimeError("模型调用失败")

    async def ok(message: dict, node: NodeSpec) -> dict:
        return {"ok": True}

    spec = _spec(["a", "b"], [("a", "b")])
    workflow = compile_workflow(spec, {"a": boom, "b": ok}, sink=trace.append)

    with pytest.raises(Exception) as excinfo:
        asyncio.run(workflow.run({}))
    assert "模型调用失败" in str(excinfo.value)

    failed = [event for event in trace if event["type"] == "node.failed"]
    assert failed and failed[0]["node_id"] == "a"
    assert "模型调用失败" in failed[0]["error"]
