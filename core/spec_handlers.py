"""把 Workflow Spec 的节点接到平台能力上。

Phase 1 先支持 agent 节点：用节点的 `instructions`/`task` 调平台 Model Gateway。
plugin 节点（迁移四个科研插件）在 Phase 2 通过 PluginRuntime 接入，届时这里会
按 plugin_id 转发。
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from core.spec_compiler import NodeHandler
from core.workflow_spec import NodeKind, NodeSpec, WorkflowSpec

DEFAULT_INSTRUCTIONS = "你是科研工作流中的一个专业 Agent。只输出结论性内容，不寒暄，不编造数据。"
MAX_INPUT_CHARS = 4000


class AgentNode:
    """一个 agent 节点：把上游 payload 渲染成提示词，调模型，返回文本。"""

    def __init__(self, gateway: Any) -> None:
        self.gateway = gateway

    async def __call__(self, message: dict[str, Any], node: NodeSpec) -> dict[str, Any]:
        instructions = str(node.config.get("instructions") or DEFAULT_INSTRUCTIONS)
        task = str(node.config.get("task") or node.title or node.id)
        payload = json.dumps(message, ensure_ascii=False)[:MAX_INPUT_CHARS]
        prompt = f"当前任务：{task}\n上游输入：{payload}\n请给出你的判断。"
        text = await asyncio.to_thread(self.gateway.complete, prompt, system=instructions)
        return {"node": node.id, "task": task, "text": (text or "").strip()[:4000]}


def build_handlers(spec: WorkflowSpec, gateway: Any) -> dict[str, NodeHandler]:
    """为 Spec 中的每个非门禁节点构造 handler。"""
    handler = AgentNode(gateway)
    handlers: dict[str, NodeHandler] = {}
    for node in spec.nodes:
        if node.kind is NodeKind.GATE:
            continue
        handlers[node.id] = handler
    return handlers
