"""IDEA 模块：文献线索梳理 → 创新性审计 → 反向质疑 → 方案优化。

四个 Agent 中，两个检索型 Agent 并行执行，审计与质疑串行汇总，最后由
Optimizer 产出可交给 RESEARCH 的 IdeaDossier。
"""

from __future__ import annotations

import asyncio

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import (
    Finding,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
)
from modules._common import agent_json, agent_text, format_inputs, read_inputs

SYSTEM_SCOUT = """你是科研文献侦察 Agent。基于你自己的知识给出与给定研究想法相关的方法线索，
用于判断创新性。你没有任何联网检索工具，因此只能给出“领域内常见做法”，
必须把每条线索标注 confidence（0-1），不得编造具体论文题目或 DOI。"""

SYSTEM_AUDITOR = """你是创新性审计 Agent。判断该想法相对已有方法是否具有真实增量，
指出最接近的已有做法、可能的增量点与“看起来新但实际常见”的风险。"""

SYSTEM_CRITIC = """你是反方审稿 Agent。你的任务是尽力找出该研究想法最可能失败的原因，
并给出可以被实验证伪的论断。不要客套，不要重复审计意见。"""

SYSTEM_OPTIMIZER = """你是研究方案优化 Agent。把审计与质疑意见转化为一份可执行的 IdeaDossier，
包含研究问题、可证伪假设、最小可行实验、评价指标、风险与退出条件。"""


class IdeaModule:
    @property
    def manifest(self) -> ModuleManifest:
        return ModuleManifest(
            module_id="IDEA",
            name="Idea Intelligence",
            version="0.2.0",
            description="科研 Idea 核查与优化（多 Agent 并行检索 + 审计 + 反方质疑）",
            capabilities=["literature_analysis", "novelty_assessment", "idea_optimization"],
        )

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        inputs = await read_inputs(context, request.input_artifacts)
        idea = str(
            request.parameters.get("idea")
            or request.task_description
            or "未提供研究想法"
        )
        background = str(request.parameters.get("background", ""))
        material = format_inputs(inputs, total_limit=4000)
        revision_tasks = request.parameters.get("revision_tasks") or []
        tasks_text = (
            str(
                [
                    {
                        "category": t.get("issue_category"),
                        "description": t.get("description"),
                        "required_action": t.get("required_action"),
                    }
                    for t in revision_tasks
                ]
            )[:2500]
            if revision_tasks
            else "无"
        )

        scout_tasks = [
            agent_json(
                context,
                agent_id="literature_scout.methods",
                system=SYSTEM_SCOUT,
                user=(
                    f"研究想法：{idea}\n背景：{background}\n已有材料：\n{material}\n\n"
                    "请输出 JSON：{\"clues\":[{\"area\":str,\"common_practice\":str,"
                    "\"confidence\":0-1}],\"evaluation_practice\":[str]}"
                ),
                required=["clues"],
            ),
            agent_json(
                context,
                agent_id="literature_scout.metrics",
                system=SYSTEM_SCOUT,
                user=(
                    f"研究想法：{idea}\n\n"
                    "请输出 JSON：{\"clues\":[{\"area\":str,\"common_practice\":str,"
                    "\"confidence\":0-1}],\"typical_metrics\":[str],\"typical_baselines\":[str]}"
                ),
                required=["clues"],
            ),
        ]
        scout_results = await asyncio.gather(*scout_tasks, return_exceptions=True)
        clues: list[dict] = []
        scout_errors = []
        for result in scout_results:
            if isinstance(result, Exception):
                scout_errors.append(str(result)[:160])
                continue
            clues.extend(result.get("clues", []))
            clues.extend(
                {"area": item, "common_practice": item, "confidence": 0.5}
                for item in result.get("typical_metrics", [])[:5]
            )

        audit = await agent_json(
            context,
            agent_id="novelty_auditor",
            system=SYSTEM_AUDITOR,
            user=(
                f"研究想法：{idea}\n背景：{background}\n"
                f"领域常见做法线索：\n{format_inputs([{'artifact_type': 'clues', 'artifact_id': 'inline', 'text': str(clues)[:3000]}])}\n"
                "请输出 JSON：{\"novelty_level\":\"low|medium|high\",\"closest_prior_work\":[str],"
                "\"increment\":str,\"risks\":[str],\"verdict\":str,\"confidence\":0-1}"
            ),
            required=["novelty_level", "verdict"],
        )

        critique = await agent_json(
            context,
            agent_id="critical_reviewer",
            system=SYSTEM_CRITIC,
            user=(
                f"研究想法：{idea}\n审计意见：{audit}\n\n"
                "请输出 JSON：{\"weaknesses\":[{\"issue\":str,\"severity\":\"major|minor\","
                "\"why\":str}],\"falsifiable_claims\":[str],\"minimal_experiment\":str}"
            ),
            required=["weaknesses"],
        )

        dossier = await agent_text(
            context,
            agent_id="idea_optimizer",
            system=SYSTEM_OPTIMIZER,
            user=(
                f"研究想法：{idea}\n背景：{background}\n"
                f"领域线索：{clues[:12]}\n审计：{audit}\n反方质疑：{critique}\n"
                f"上一轮审稿要求（本轮必须回应）：{tasks_text}\n\n"
                "写一份 800 字以内的 IdeaDossier，Markdown，包含小节：研究问题、可证伪假设、"
                "最小可行实验、评价指标、已知风险、退出条件。不要编造引用。"
            ),
            profile="writer",
        )

        dossier_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="IDEA_DOSSIER",
            filename="idea_dossier.md",
            content=dossier,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )
        assessment_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="IDEA_ASSESSMENT",
            filename="novelty_assessment.json",
            content=(
                "{\"idea\": "
                + _json_str(idea)
                + ", \"audit\": "
                + _json_str(audit)
                + ", \"critique\": "
                + _json_str(critique)
                + ", \"clue_count\": "
                + str(len(clues))
                + "}"
            ),
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        severity = "warning" if audit.get("novelty_level") == "low" else "info"
        findings = [
            Finding(
                category="idea_novelty",
                severity=severity,
                description=(
                    f"创新性判断：{audit.get('novelty_level')}；{audit.get('verdict', '')}"
                )[:500],
                evidence_artifact_ids=[assessment_ref.artifact_id],
                confidence=_confidence(audit),
                requires_action=severity == "warning",
            )
        ]
        for weakness in critique.get("weaknesses", [])[:3]:
            findings.append(
                Finding(
                    category="method_error",
                    severity="major" if weakness.get("severity") == "major" else "warning",
                    description=str(weakness.get("issue", ""))[:300],
                    evidence_artifact_ids=[assessment_ref.artifact_id],
                    confidence=_confidence(weakness),
                    requires_action=weakness.get("severity") == "major",
                )
            )

        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=self.manifest.module_id,
            status=ModuleStatus.COMPLETED,
            output_artifacts=[dossier_ref, assessment_ref],
            findings=findings,
            metrics={
                "clue_count": len(clues),
                "novelty_level": audit.get("novelty_level"),
                "scout_errors": scout_errors,
                "revision_round": request.revision_round,
            },
            summary=f"IDEA 完成：创新性={audit.get('novelty_level')}，线索 {len(clues)} 条",
        )


def _json_str(value: object) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def _confidence(payload: dict) -> float | None:
    value = payload.get("confidence")
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return None
