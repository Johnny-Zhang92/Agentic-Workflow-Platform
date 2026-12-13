"""Workflow Spec：平台自有的、可序列化的工作流描述。

分工（见 docs/specs/05-...-V3.1.md §3.1）：

- **描述**归平台：Spec 是节点、边、门禁与 UI 元数据的真源，用于注册、版本、
  模板、拓扑渲染与 diff；
- **执行**归 MAF：Spec 由 `core.spec_compiler` 编译成 MAF `Workflow`。

这样做的直接收益是可观测性：图由平台构建，平台就能给每个节点套上报层，
而不是等 MAF 把子图事件"外泄"（PoC-03 已证明它不会）。
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, model_validator

MAX_NODES = 64


class NodeKind(str, Enum):
    """节点类型。决定运行时由谁提供 handler，以及 UI 如何渲染。"""

    PLUGIN = "plugin"  # 一个科研插件（内部可能还有自己的图）
    AGENT = "agent"  # 单个 Agent 角色
    GATE = "gate"  # 人工门禁
    FANOUT = "fanout"  # 显式分叉点（可空操作）
    FANIN = "fanin"  # 显式汇合点（可空操作）


class NodeSpec(BaseModel):
    id: str = Field(min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_.:-]+$")
    kind: NodeKind
    title: str = ""
    plugin_id: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class EdgeSpec(BaseModel):
    source: str = Field(min_length=1, max_length=64)
    target: str = Field(min_length=1, max_length=64)


class WorkflowSpec(BaseModel):
    """一张可序列化的工作流图。"""

    id: str = Field(min_length=1, max_length=64)
    name: str = ""
    version: str = "1.0.0"
    entry: str | None = None
    nodes: list[NodeSpec] = Field(min_length=1, max_length=MAX_NODES)
    edges: list[EdgeSpec] = Field(default_factory=list)

    # ------------------------------------------------------------------ 校验
    @model_validator(mode="after")
    def _validate_graph(self) -> "WorkflowSpec":
        by_id: dict[str, NodeSpec] = {}
        for node in self.nodes:
            if node.id in by_id:
                raise ValueError(f"节点 id 重复：{node.id}")
            by_id[node.id] = node

        seen: set[tuple[str, str]] = set()
        for edge in self.edges:
            if edge.source not in by_id:
                raise ValueError(f"边引用了不存在的源节点：{edge.source}")
            if edge.target not in by_id:
                raise ValueError(f"边引用了不存在的目标节点：{edge.target}")
            if edge.source == edge.target:
                raise ValueError(f"不允许自环：{edge.source}")
            key = (edge.source, edge.target)
            if key in seen:
                raise ValueError(f"重复的边：{edge.source} -> {edge.target}")
            seen.add(key)

        entry = self.entry or self.nodes[0].id
        if entry not in by_id:
            raise ValueError(f"入口节点不存在：{entry}")
        if any(edge.target == entry for edge in self.edges):
            raise ValueError(f"入口节点不能有入边：{entry}")

        reachable = self.reachable_from(entry)
        unreachable = sorted(set(by_id) - reachable)
        if unreachable:
            raise ValueError(f"存在不可达节点：{unreachable}")

        if not self.is_acyclic():
            raise ValueError("Workflow Spec 必须是 DAG（MVP 不支持环）")

        # 回写推导出的入口，保证序列化结果自洽
        self.entry = entry
        return self

    # ------------------------------------------------------------------ 查询
    def node(self, node_id: str) -> NodeSpec:
        for node in self.nodes:
            if node.id == node_id:
                return node
        raise KeyError(node_id)

    def successors(self, node_id: str) -> list[str]:
        return [edge.target for edge in self.edges if edge.source == node_id]

    def predecessors(self, node_id: str) -> list[str]:
        return [edge.source for edge in self.edges if edge.target == node_id]

    def reachable_from(self, start: str) -> set[str]:
        seen = {start}
        frontier = [start]
        while frontier:
            current = frontier.pop()
            for target in self.successors(current):
                if target not in seen:
                    seen.add(target)
                    frontier.append(target)
        return seen

    def is_acyclic(self) -> bool:
        indegree = {node.id: len(self.predecessors(node.id)) for node in self.nodes}
        queue = [node_id for node_id, degree in indegree.items() if degree == 0]
        visited = 0
        while queue:
            current = queue.pop()
            visited += 1
            for target in self.successors(current):
                indegree[target] -= 1
                if indegree[target] == 0:
                    queue.append(target)
        return visited == len(self.nodes)

    def gates(self) -> list[NodeSpec]:
        return [node for node in self.nodes if node.kind is NodeKind.GATE]

    def to_graph_dict(self) -> dict[str, Any]:
        """给前端渲染用的最小图描述（与 MAF 的 to_dict 无关）。"""
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "entry": self.entry,
            "nodes": [
                {
                    "id": node.id,
                    "kind": node.kind.value,
                    "title": node.title or node.id,
                    "plugin_id": node.plugin_id,
                }
                for node in self.nodes
            ],
            "edges": [{"source": edge.source, "target": edge.target} for edge in self.edges],
        }
