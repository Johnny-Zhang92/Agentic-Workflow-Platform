"""把既有科研插件桥接成 Spec 节点（Strangler 第一刀）。

插件（`arp.idea` 等）仍然走原来的 `PluginRuntime.execute`：构造 PluginContext、
校验权限、落 StageRun、发事件。这里只做三件事：

1. 把 Spec 节点的输入转成 `task_description`；
2. 在**工作线程**里调用 `runtime.execute`（它内部用 `asyncio.run`，不能直接跑在事件循环里）；
3. 把 `PluginResult` 收敛成节点输出，供下游节点与产物逻辑使用。

插件的 stage 由 `plugin_id` 反查；未知插件在编译期就报错，不拖到运行期。
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from core.contracts import ArtifactRef
from core.orchestrator import STAGE_PLUGIN
from core.spec_compiler import NodeHandler, SpecCompileError
from core.workflow_spec import NodeKind, NodeSpec, WorkflowSpec

_PLUGIN_STAGE = {plugin: stage for stage, plugin in STAGE_PLUGIN.items()}
MAX_TASK_CHARS = 4000


@dataclass(frozen=True)
class RunContext:
    """一次运行的上下文：插件需要它来写 StageRun、产物与事件。"""

    project_id: str
    run_id: str
    spec: WorkflowSpec
    input: dict[str, Any] = field(default_factory=dict)


class PluginNode:
    def __init__(self, node: NodeSpec, context: RunContext, runtime: Any, registry: Any) -> None:
        self.node = node
        self.context = context
        self.runtime = runtime
        self.registry = registry

    def plugin_id(self) -> str:
        plugin_id = self.node.plugin_id or str(self.node.config.get("plugin_id") or "")
        if not plugin_id:
            raise SpecCompileError(f"plugin 节点 {self.node.id} 缺少 plugin_id")
        return plugin_id

    def stage(self):
        stage = _PLUGIN_STAGE.get(self.plugin_id())
        if stage is None:
            raise SpecCompileError(f"插件 {self.plugin_id()} 没有对应的科研阶段")
        return stage

    async def __call__(self, message: dict[str, Any], node: NodeSpec) -> dict[str, Any]:
        plugin_id = self.plugin_id()
        stage = self.stage()
        loaded = self.registry.get(plugin_id)

        task = str(node.config.get("task") or self._compose_task(message))[:MAX_TASK_CHARS]
        input_refs = self._input_artifacts(message)

        # runtime.execute 内部 asyncio.run(...)，必须离开当前事件循环
        result = await asyncio.to_thread(
            self.runtime.execute,
            project_id=self.context.project_id,
            run_id=self.context.run_id,
            stage=stage,
            loaded=loaded,
            input_artifacts=input_refs,
            task_description=task,
            parameters=dict(node.config.get("parameters") or {}),
        )

        if result.status.value != "COMPLETED":
            raise RuntimeError(
                f"插件 {plugin_id} 执行失败：{result.error_message or result.status.value}"
            )

        return {
            "node": node.id,
            "plugin_id": plugin_id,
            "status": result.status.value,
            "summary": result.summary,
            # mode="json" 把枚举/日期序列化成 JSON 原生类型：MAF 的 checkpoint
            # 用 pickle + 类型白名单，带自定义类型会导致 checkpoint 写不进去。
            "artifacts": [ref.model_dump(mode="json") for ref in result.artifacts],
            "metrics": result.metrics,
        }

    def _compose_task(self, message: dict[str, Any]) -> str:
        """下游插件需要原始 Idea + 上游结论，而不是一串 JSON。"""
        idea = str((self.context.input or {}).get("idea") or "").strip()
        upstream = message.get("summary") or message.get("text") or ""
        if not upstream and message.get("idea"):
            upstream = str(message["idea"])
        parts = [f"研究想法：{idea}"] if idea else []
        if upstream:
            parts.append(f"上游产出：{str(upstream)[:1200]}")
        if not parts:
            return json.dumps(message, ensure_ascii=False)
        return "\n\n".join(parts)

    @staticmethod
    def _input_artifacts(message: dict[str, Any]) -> list[ArtifactRef]:
        """把上游节点产物转回 ArtifactRef，供插件读取材料。"""
        refs: list[ArtifactRef] = []
        for item in message.get("artifacts") or []:
            if not isinstance(item, dict):
                continue
            try:
                refs.append(ArtifactRef.model_validate(item))
            except Exception:  # noqa: BLE001 - 非本平台的产物引用直接跳过
                continue
        return refs


def build_plugin_handlers(spec: WorkflowSpec, context: RunContext, *, runtime: Any, registry: Any) -> dict[str, NodeHandler]:
    """为 Spec 中的 plugin 节点构造 handler。"""
    handlers: dict[str, NodeHandler] = {}
    for node in spec.nodes:
        if node.kind is NodeKind.PLUGIN:
            handlers[node.id] = PluginNode(node, context, runtime, registry)
    return handlers
