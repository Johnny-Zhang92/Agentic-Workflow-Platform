"""Workflow Spec Registry：已注册的工作流模板。

Spec 是平台自有的图描述（core.workflow_spec），这里负责存取、版本与默认模板。
UI 从这里拿拓扑，运行时把同一份 Spec 交给 RunManager。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import select

from core.db import WorkflowSpecRow, utcnow
from core.workflow_spec import WorkflowSpec

DEMO_SPEC: dict[str, Any] = {
    "id": "wf.idea_brief.gated",
    "name": "Idea 简报（3 路并行 + 门禁）",
    "version": "1.0.0",
    "nodes": [
        {
            "id": "seed",
            "kind": "agent",
            "title": "任务拆分",
            "config": {
                "task": "把研究想法拆成文献、方法、风险三个分析维度，各写一句话指令",
                "instructions": "你是课题组负责人，只输出三条并行指令。",
            },
        },
        {
            "id": "lit",
            "kind": "agent",
            "title": "文献定位",
            "config": {
                "task": "给出该想法所属研究脉络与检索式",
                "instructions": "你是文献定位专家，4 句以内，不得编造论文标题。",
            },
        },
        {
            "id": "method",
            "kind": "agent",
            "title": "方法可行性",
            "config": {
                "task": "判断技术路线是否可行，给出最小可验证实验",
                "instructions": "你是实验方法评审，4 句以内，给可执行方案。",
            },
        },
        {
            "id": "risk",
            "kind": "agent",
            "title": "风险与贡献",
            "config": {
                "task": "指出新颖性来源与最可能失败的环节",
                "instructions": "你是风险评估专家，4 句以内，直接说风险。",
            },
        },
        {
            "id": "merge",
            "kind": "fanin",
            "title": "合议",
            "config": {
                "task": "把三份并行意见合并成一份方案",
                "instructions": "你是综合执笔人，输出 3-5 句可执行方案。",
                "artifact": {"type": "idea_brief", "filename": "idea-brief.md", "section": "研究方案"},
            },
        },
        {
            "id": "gate.plan",
            "kind": "gate",
            "title": "确认研究方案",
            "config": {"prompt": "是否接受这份研究方案并进入下一步？"},
        },
        {
            "id": "final",
            "kind": "agent",
            "title": "下一步计划",
            "config": {
                "task": "基于已批准的方案给出下一步三条行动",
                "instructions": "你是项目经理，输出三条编号行动。",
            },
        },
    ],
    "edges": [
        {"source": "seed", "target": "lit"},
        {"source": "seed", "target": "method"},
        {"source": "seed", "target": "risk"},
        {"source": "lit", "target": "merge"},
        {"source": "method", "target": "merge"},
        {"source": "risk", "target": "merge"},
        {"source": "merge", "target": "gate.plan"},
        {"source": "gate.plan", "target": "final"},
    ],
}


PLUGIN_SPEC: dict[str, Any] = {
    "id": "wf.idea_plugin",
    "name": "IDEA 插件（文献核查 → 门禁 → 下一步）",
    "version": "1.0.0",
    "nodes": [
        {
            "id": "idea",
            "kind": "plugin",
            "title": "IDEA 插件",
            "plugin_id": "arp.idea",
            "config": {
                "artifact": {"type": "idea_brief", "filename": "idea-audit.md", "section": "核查结论"}
            },
        },
        {"id": "gate.idea", "kind": "gate", "title": "确认研究方案", "config": {"prompt": "是否接受 IDEA 插件的核查结论？"}},
        {
            "id": "next",
            "kind": "agent",
            "title": "下一步",
            "config": {
                "task": "基于已批准的核查结论给出三条下一步动作",
                "instructions": "你是项目经理，输出三条编号行动，不要重复已有结论。",
            },
        },
    ],
    "edges": [
        {"source": "idea", "target": "gate.idea"},
        {"source": "gate.idea", "target": "next"},
    ],
}

FULL_SPEC: dict[str, Any] = {
    "id": "wf.research_full",
    "name": "科研全流程（IDEA → RESEARCH → WRITING → REVIEW）",
    "version": "1.0.0",
    "nodes": [
        {"id": "idea", "kind": "plugin", "title": "IDEA 核查", "plugin_id": "arp.idea"},
        {"id": "gate.idea", "kind": "gate", "title": "确认研究方向", "config": {"prompt": "IDEA 核查结论是否接受？"}},
        {"id": "research", "kind": "plugin", "title": "研究执行", "plugin_id": "arp.research"},
        {"id": "gate.research", "kind": "gate", "title": "确认研究结果", "config": {"prompt": "实验结果是否接受？"}},
        {"id": "writing", "kind": "plugin", "title": "论文撰写", "plugin_id": "arp.writing"},
        {"id": "review", "kind": "plugin", "title": "同行评审", "plugin_id": "arp.review"},
        {"id": "gate.review", "kind": "gate", "title": "确认评审意见", "config": {"prompt": "评审结论是否接受？"}},
        {
            "id": "next",
            "kind": "agent",
            "title": "定稿建议",
            "config": {
                "task": "根据全流程产出给出定稿与投稿建议",
                "instructions": "你是课题组负责人，输出三条编号建议，不要重复已有结论。",
            },
        },
    ],
    "edges": [
        {"source": "idea", "target": "gate.idea"},
        {"source": "gate.idea", "target": "research"},
        {"source": "research", "target": "gate.research"},
        {"source": "gate.research", "target": "writing"},
        {"source": "writing", "target": "review"},
        {"source": "review", "target": "gate.review"},
        {"source": "gate.review", "target": "next"},
    ],
}

DEMO_SPECS = (DEMO_SPEC, PLUGIN_SPEC, FULL_SPEC)


class SpecRegistry:
    def __init__(self, session_factory: Any) -> None:
        self.session_factory = session_factory

    def seed_demo(self) -> None:
        """登记/刷新默认模板（已存在且内容一致时保持不动）。"""
        for demo in DEMO_SPECS:
            with self.session_factory() as session:
                row = session.get(WorkflowSpecRow, demo["id"])
                if row is None:
                    session.add(
                        WorkflowSpecRow(
                            id=demo["id"],
                            name=demo["name"],
                            version=demo["version"],
                            spec_json=demo,
                            created_at=utcnow(),
                            updated_at=utcnow(),
                        )
                    )
                    session.commit()
                    continue
                if row.spec_json != demo:
                    row.name = demo["name"]
                    row.version = demo["version"]
                    row.spec_json = demo
                    row.updated_at = utcnow()
                    session.commit()

    def list(self) -> list[dict[str, Any]]:
        with self.session_factory() as session:
            rows = list(session.scalars(select(WorkflowSpecRow).order_by(WorkflowSpecRow.id)))
            return [_to_dict(row) for row in rows]

    def get(self, spec_id: str) -> dict[str, Any] | None:
        with self.session_factory() as session:
            row = session.get(WorkflowSpecRow, spec_id)
            return _to_dict(row) if row else None

    def upsert(self, spec: WorkflowSpec) -> dict[str, Any]:
        with self.session_factory() as session:
            row = session.get(WorkflowSpecRow, spec.id)
            payload = spec.model_dump(mode="json")
            if row is None:
                row = WorkflowSpecRow(
                    id=spec.id,
                    name=spec.name,
                    version=spec.version,
                    spec_json=payload,
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
                session.add(row)
            else:
                row.name = spec.name
                row.version = spec.version
                row.spec_json = payload
                row.updated_at = utcnow()
            session.commit()
            return _to_dict(row)


def _to_dict(row: WorkflowSpecRow) -> dict[str, Any]:
    spec = WorkflowSpec.model_validate(row.spec_json)
    return {
        "id": row.id,
        "name": row.name,
        "version": row.version,
        "graph": spec.to_graph_dict(),
        "spec": row.spec_json,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
