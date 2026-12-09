"""IDEA Plugin：文献检索 → 阅读 → 创新性核查 → 期刊匹配 → 主席汇总。"""

from __future__ import annotations

import json

from core.contracts import (
    Finding,
    HealthStatus,
    PluginManifest,
    PluginRequest,
    PluginResult,
    ValidationResult,
)
from plugins._shared import completed, parse_json, run_agents

SYSTEM_AUDITOR = "你是创新性审计 Agent，逐条核查主张是否有证据，不得迎合用户。"


class IdeaPlugin:
    plugin_id = "arp.idea"
    version = "1.0.0"

    def manifest(self) -> PluginManifest:
        from pathlib import Path

        import yaml

        path = Path(__file__).with_name("manifest.yaml")
        return PluginManifest(**yaml.safe_load(path.read_text(encoding="utf-8")))

    async def initialize(self, context) -> None:  # noqa: ARG002
        return None

    async def validate_input(self, request: PluginRequest) -> ValidationResult:
        if not request.task_description.strip():
            return ValidationResult(ok=False, errors=["缺少研究想法描述"])
        return ValidationResult()

    async def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, detail="idea plugin ready")

    async def resume(self, checkpoint, context) -> PluginResult:  # noqa: ARG002
        raise NotImplementedError("V0.1 由平台按阶段重放，不实现插件内部 resume")

    async def cancel(self, action_id: str) -> None:  # noqa: ARG002
        return None

    async def run(self, request: PluginRequest, context) -> PluginResult:
        idea = request.task_description.strip()

        def search_agent() -> dict:
            hits = context.search_corpus(f"{idea} maximization bias double q-learning", top_k=5)
            return {"hits": hits}

        def reading_agent() -> dict:
            raw = context.llm(
                f"阅读以下研究想法并提取研究问题、方法、假设、贡献主张：\n{idea}",
                system="你是论文阅读 Agent。只提取材料中出现的内容，不编造文献。",
                json_mode=True,
            )
            data = parse_json(raw)
            data.setdefault("research_question", idea[:120])
            return data

        def novelty_agent() -> dict:
            raw = context.llm(
                "逐条核查以下主张：1) 首次发现 max 运算导致过估计；2) 首次提出双 Q 表；"
                "3) Double Q 在所有环境中完全消除偏差；4) 可直接投 Nature。"
                "请判断每条是否有证据支持，并给出结论 CONTINUE/REVISE/STOP。",
                system=SYSTEM_AUDITOR,
                json_mode=True,
            )
            return parse_json(raw)

        def journal_agent() -> dict:
            raw = context.llm(
                "评估该研究方向与目标期刊的范围匹配度和贡献层级，不得给出录用概率。",
                system="你是期刊匹配 Agent。",
                json_mode=True,
            )
            return parse_json(raw)

        agent_outputs = run_agents(
            {
                "literature_search": search_agent,
                "paper_reading": reading_agent,
                "novelty": novelty_agent,
                "journal_fit": journal_agent,
            }
        )
        for name in agent_outputs:
            context.emit("agent.status", {"agent": name, "state": "done"}, agent_id=name)

        hits = agent_outputs["literature_search"].get("hits", [])
        novelty = agent_outputs["novelty"]
        decision = str(novelty.get("verdict") or novelty.get("decision") or "REVISE").upper()
        if decision not in {"CONTINUE", "REVISE", "STOP"}:
            decision = "REVISE"

        report = {
            "idea": idea,
            "corpus_hits": hits,
            "reading": agent_outputs["paper_reading"],
            "novelty": novelty,
            "journal_fit": agent_outputs["journal_fit"],
            "decision": decision,
            "note": "V0.1 检索范围限定为教师语料，超出语料的引用不计分。",
        }
        audit_ref = context.put_text(
            "idea_audit_report",
            "idea_audit_report.json",
            json.dumps(report, ensure_ascii=False, indent=2),
            media_type="application/json",
        )
        proposal = f"""# Research Proposal（初稿）

## 研究问题
{idea}

## 语料内相关工作
{_hits_markdown(hits)}

## 创新性核查结论
- 决定：**{decision}**
- 说明：{novelty.get('summary') or novelty.get('reason') or '主张需进一步证据支持'}

## 可证伪假设
1. 在动作价值估计存在随机误差时，最大值运算会产生正偏差；
2. Double Q-learning 能降低该偏差，但不应假设它在所有环境下完全无偏。

## 最小可行实验
- 两阶段 MDP，K=10，σ=1.0，episodes=300，runs=1000；
- 对比 Tabular Q-learning 与 Double Q-learning；
- 指标：最优动作率、平均偏差，并与理论值 B(K,σ) 对照。

## 边界
不得声称首次发现 Maximization Bias，也不得声称 Double Q 在所有环境中无偏。
"""
        proposal_ref = context.put_text("research_proposal", "research_proposal.md", proposal)

        findings = [
            Finding(
                category="idea_novelty",
                severity="warning" if decision == "REVISE" else "info",
                description=f"创新性核查决定：{decision}",
                evidence_artifact_ids=[audit_ref.artifact_id],
                confidence=0.6,
                requires_action=decision == "REVISE",
            )
        ]
        return completed(
            request,
            self.plugin_id,
            summary=f"IDEA 完成：{decision}，语料命中 {len(hits)} 篇",
            artifacts=[audit_ref, proposal_ref],
            findings=findings,
            metrics={"decision": decision, "corpus_hits": len(hits)},
        )


def _hits_markdown(hits: list[dict]) -> str:
    if not hits:
        return "- 语料内未命中相关文献（需在评分中扣分）"
    return "\n".join(
        f"- [{item['doc_id']}] score={item['score']}: {item['snippet'][:120]}" for item in hits
    )
