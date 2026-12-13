"""把 WorkflowSpec 编译成 MAF Workflow。

与"插件自己 new 一个 Workflow"的区别：图是平台按 Spec 建的，因此平台知道每个
节点、能在每个节点上挂上报与超时，前端拿到的执行状态和拓扑天然一致
（PoC-03 证明了子图内部事件不会自己冒泡上来）。

节点 handler 约定：

    async def handler(message: dict, node: NodeSpec) -> dict | None

- 入参是上一个节点发出的 dict；fan-in 节点收到 `{"inputs": [...]}`；
- 返回 dict 表示继续传给后继节点，返回 None 表示本节点是终点。
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Awaitable, Callable
from typing import Any

from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler, response_handler

from core.workflow_spec import NodeKind, NodeSpec, WorkflowSpec

TraceSink = Callable[[dict[str, Any]], None]
NodeHandler = Callable[[dict[str, Any], NodeSpec], Awaitable[dict[str, Any] | None] | dict[str, Any] | None]


class SpecCompileError(ValueError):
    """Spec 无法编译成可执行的图。"""


def _emit(sink: TraceSink | None, event_type: str, node: NodeSpec, **payload: Any) -> None:
    if sink is None:
        return
    sink({"type": event_type, "node_id": node.id, "kind": node.kind.value, **payload})


async def _invoke(fn: NodeHandler, message: dict[str, Any], node: NodeSpec) -> dict[str, Any] | None:
    result = fn(message, node)
    if inspect.isawaitable(result):
        result = await result
    if result is not None and not isinstance(result, dict):
        raise SpecCompileError(f"节点 {node.id} 的 handler 必须返回 dict 或 None，收到 {type(result).__name__}")
    if result is not None:
        # 节点消息会被写进 MAF checkpoint（pickle + 类型白名单），
        # 混入枚举/自定义类会让 checkpoint 静默失败，所以在这里直接拦住。
        try:
            json.dumps(result, ensure_ascii=False)
        except TypeError as exc:
            raise SpecCompileError(
                f"节点 {node.id} 的输出不是 JSON-safe 的（{exc}）；"
                "请用 model_dump(mode='json') 或只返回基本类型"
            ) from exc
    return result


class _NodeExecutor(Executor):
    """单入单出/扇出节点：接收 dict，处理后可继续下发。"""

    def __init__(self, node: NodeSpec, fn: NodeHandler, sink: TraceSink | None, *, terminal: bool) -> None:
        super().__init__(id=node.id)
        self._node = node
        self._fn = fn
        self._sink = sink
        self._terminal = terminal

    @handler
    async def handle(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        _emit(self._sink, "node.started", self._node)
        try:
            result = await _invoke(self._fn, message, self._node)
        except Exception as exc:  # noqa: BLE001
            _emit(self._sink, "node.failed", self._node, error=f"{type(exc).__name__}: {exc}"[:300])
            raise
        _emit(self._sink, "node.completed", self._node, result=result)
        if result is None:
            return
        if self._terminal:
            await ctx.yield_output(result)
        else:
            await ctx.send_message(result)


class _FanInExecutor(Executor):
    """汇合节点：MAF 的 fan-in 边组会把上游消息聚成 list 一次送入。"""

    def __init__(self, node: NodeSpec, fn: NodeHandler, sink: TraceSink | None, *, terminal: bool) -> None:
        super().__init__(id=node.id)
        self._node = node
        self._fn = fn
        self._sink = sink
        self._terminal = terminal

    @handler
    async def handle(self, messages: list[dict], ctx: WorkflowContext[dict]) -> None:
        _emit(self._sink, "node.started", self._node, inputs=len(messages))
        try:
            result = await _invoke(self._fn, {"inputs": list(messages)}, self._node)
        except Exception as exc:  # noqa: BLE001
            _emit(self._sink, "node.failed", self._node, error=f"{type(exc).__name__}: {exc}"[:300])
            raise
        _emit(self._sink, "node.completed", self._node, inputs=len(messages), result=result)
        if result is None:
            return
        if self._terminal:
            await ctx.yield_output(result)
        else:
            await ctx.send_message(result)


class GateRejected(RuntimeError):
    """门禁被驳回。RunManager 据此把运行标记为 REJECTED 而不是 FAILED。"""

    def __init__(self, node_id: str) -> None:
        super().__init__(f"门禁被驳回：{node_id}")
        self.node_id = node_id


class _GateExecutor(Executor):
    """人工门禁：`request_info` 停下等人，外部批准后放行，驳回则中止。

    门禁不需要 handler：它的行为由平台定义，审批结果来自 API。
    """

    def __init__(self, node: NodeSpec, sink: TraceSink | None, *, terminal: bool) -> None:
        super().__init__(id=node.id)
        self._node = node
        self._sink = sink
        self._terminal = terminal

    @handler
    async def ask(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        ctx.set_state("pending", message)
        prompt = str(self._node.config.get("prompt") or self._node.title or f"确认 {self._node.id}")
        _emit(self._sink, "gate.pending", self._node, request_id=self._node.id, prompt=prompt)
        await ctx.request_info(
            {"node_id": self._node.id, "prompt": prompt, "payload": message},
            response_type=bool,
            request_id=self._node.id,
        )

    @response_handler
    async def answer(self, original: Any, response: bool, ctx: WorkflowContext[dict]) -> None:
        pending = dict(ctx.get_state("pending", {}) or {})
        approved = bool(response)
        _emit(self._sink, "gate.resolved", self._node, request_id=self._node.id, approved=approved)
        if not approved:
            raise GateRejected(self._node.id)
        result = {**pending, "gate": self._node.id, "approved": True}
        if self._terminal:
            await ctx.yield_output(result)
        else:
            await ctx.send_message(result)


def compile_workflow(
    spec: WorkflowSpec,
    handlers: dict[str, NodeHandler],
    *,
    sink: TraceSink | None = None,
    checkpoint_storage: Any | None = None,
    name: str | None = None,
) -> Any:
    """按 Spec 构建 MAF Workflow。

    Args:
        spec: 已经通过校验的 Workflow Spec。
        handlers: node_id -> handler。缺失即视为配置错误，编译期就报出来，
            而不是等运行到一半才 500。
        sink: 产品事件接收器（通常是 EventBus 的 emit 包装）。
        checkpoint_storage: MAF CheckpointStorage，门禁恢复需要。
    """
    missing = sorted(
        {node.id for node in spec.nodes if node.kind is not NodeKind.GATE} - set(handlers)
    )
    if missing:
        raise SpecCompileError(f"以下节点缺少 handler：{missing}")

    executors: dict[str, Executor] = {}
    for node in spec.nodes:
        multi_input = len(spec.predecessors(node.id)) > 1
        terminal = not spec.successors(node.id)
        if node.kind is NodeKind.GATE:
            executors[node.id] = _GateExecutor(node, sink, terminal=terminal)
            continue
        cls = _FanInExecutor if multi_input else _NodeExecutor
        executors[node.id] = cls(node, handlers[node.id], sink, terminal=terminal)

    entry = spec.entry or spec.nodes[0].id
    builder = WorkflowBuilder(
        name=name or spec.name or spec.id,
        start_executor=executors[entry],
        checkpoint_storage=checkpoint_storage,
    )

    # 同一个源节点要么"单后继"，要么整体扇出；两种边类型不能混用。
    # 多前驱的目标由下面的 fan-in 边组统一建边，这里必须跳过，避免重复边。
    for node in spec.nodes:
        targets = [
            target
            for target in spec.successors(node.id)
            if len(spec.predecessors(target)) == 1
        ]
        if not targets:
            continue
        target_executors = [executors[target] for target in targets]
        if len(target_executors) == 1:
            builder.add_edge(executors[node.id], target_executors[0])
        else:
            builder.add_fan_out_edges(executors[node.id], target_executors)

    # 汇合：多前驱的节点用 fan-in 边组连接
    for node in spec.nodes:
        sources = spec.predecessors(node.id)
        if len(sources) > 1:
            builder.add_fan_in_edges([executors[source] for source in sources], executors[node.id])

    return builder.build()
