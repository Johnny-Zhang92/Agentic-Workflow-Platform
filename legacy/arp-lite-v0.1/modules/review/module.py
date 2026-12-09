"""REVIEW 模块：三位审稿人并行独立评审 → 主编汇总决定 → 结构化 RevisionTask。

路由约束：问题类别必须落在 configs/revision_rules.yaml 定义的集合内，
target_module 只能是 IDEA / RESEARCH / WRITING / REVIEW。
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import (
    Finding,
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
    ReviewDecision,
    RevisionTask,
)
from modules._common import agent_json, format_inputs, read_inputs

# 与 configs/revision_rules.yaml 保持一致
CATEGORY_TO_MODULE = {
    "idea_novelty": "IDEA",
    "idea_scope": "IDEA",
    "related_work": "IDEA",
    "method_error": "RESEARCH",
    "algorithm_error": "RESEARCH",
    "missing_baseline": "RESEARCH",
    "experiment_support": "RESEARCH",
    "paper_structure": "WRITING",
    "figure_inconsistency": "WRITING",
    "citation_error": "WRITING",
    "reviewer_conflict": "REVIEW",
}
SEVERITY_RANK = {"minor": 1, "major": 2, "critical": 3}
PRIORITY = {3: "high", 2: "high", 1: "medium"}

REVIEWER_SYSTEM = """你是同行评审 Agent，只评审分配给你的维度。
规则：
- 只依据稿件与材料中的证据；材料没有的内容不得假设存在；
- 每条问题必须给出 category（只能从给定列表选）、severity（minor/major/critical）、
  description、required_action；
- 不允许以“建议补充更多实验”这类空话代替具体可执行要求；
- 评分 0-1，1 表示达到可发表标准。"""

DIMENSIONS = [
    (
        "method_reviewer",
        "方法维度：研究问题是否清晰、方法是否成立、与已有方法的差异是否论证充分",
        ["idea_novelty", "idea_scope", "related_work", "method_error", "algorithm_error"],
    ),
    (
        "experiment_reviewer",
        "实验维度：baseline 是否充分、指标是否合理、结论是否被数据支持、可复现信息是否齐全",
        ["missing_baseline", "experiment_support", "algorithm_error"],
    ),
    (
        "writing_reviewer",
        "写作维度：结构、图表与正文一致性、引用规范、表述准确性",
        ["paper_structure", "figure_inconsistency", "citation_error"],
    ),
]

EDITOR_SYSTEM = """你是主编 Agent。汇总三位审稿人的意见，给出最终决定：
accept / minor_revision / major_revision / reject。
规则：存在 critical 问题不得 accept；证据不足以支持核心结论不得 accept。
只输出要求的 JSON。"""


class ReviewModule:
    @property
    def manifest(self) -> ModuleManifest:
        return ModuleManifest(
            module_id="REVIEW",
            name="Peer Review",
            version="0.2.0",
            description="多审稿人独立评审、主编汇总与修改任务生成",
            capabilities=["multi_reviewer", "decision", "revision_task"],
            default_timeout_seconds=900,
        )

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult:
        inputs = await read_inputs(context, request.input_artifacts, limit=4000)
        material = format_inputs(inputs, total_limit=9000)
        previous = request.parameters.get("revision_tasks") or []
        previous_text = (
            json.dumps(
                [
                    {
                        "category": item.get("issue_category"),
                        "description": item.get("description"),
                        "required_action": item.get("required_action"),
                    }
                    for item in previous
                ],
                ensure_ascii=False,
            )[:2500]
            if previous
            else "（本轮为首次审稿，无上一轮问题）"
        )

        reviews = await asyncio.gather(
            *[
                agent_json(
                    context,
                    agent_id=agent_id,
                    system=REVIEWER_SYSTEM,
                    user=(
                        f"评审维度：{dimension}\n"
                        f"允许的问题类别：{allowed}\n"
                        f"稿件与材料：\n{material}\n"
                        f"上一轮审稿问题：{previous_text}\n"
                        f"当前修改轮次：{request.revision_round}\n\n"
                        "请先用证据核对上一轮问题是否真的解决：已解决的不要再提；"
                        "未解决或仅口头承诺的，升级为 major。然后再给新问题。\n"
                        "请输出 JSON：{\"dimension\":str,\"score\":0-1,"
                        "\"issues\":[{\"category\":str,\"severity\":\"minor|major|critical\","
                        "\"description\":str,\"required_action\":str}],\"summary\":str}"
                    ),
                    required=["issues", "score"],
                )
                for agent_id, dimension, allowed in DIMENSIONS
            ],
            return_exceptions=True,
        )

        reviewer_reports: list[dict[str, Any]] = []
        errors: list[str] = []
        for name, result in zip([d[0] for d in DIMENSIONS], reviews, strict=True):
            if isinstance(result, Exception):
                errors.append(f"{name}: {result}"[:200])
                reviewer_reports.append({"dimension": name, "score": 0.0, "issues": [], "failed": True})
            else:
                reviewer_reports.append(result)

        issues = self._normalize_issues(reviewer_reports)
        scores = [float(r.get("score", 0)) for r in reviewer_reports if not r.get("failed")]
        mean_score = sum(scores) / len(scores) if scores else 0.0

        editor = await agent_json(
            context,
            agent_id="editor_in_chief",
            system=EDITOR_SYSTEM,
            user=(
                f"审稿人意见：{json.dumps(reviewer_reports, ensure_ascii=False)[:7000]}\n"
                f"标准化问题：{json.dumps(issues, ensure_ascii=False)[:2000]}\n"
                f"上一轮问题：{previous_text}\n"
                f"平均分：{mean_score:.2f}，轮次：{request.revision_round}\n\n"
                "评审基准：这是一项范围明确的实证研究，评价重点是证据是否支持结论、"
                "实验设计与可复现信息是否充分，不要求提出全新算法。\n"
                "若上一轮问题已被修改后材料解决，且没有 critical 问题，应给出 accept 或 minor_revision。\n"
                "请输出 JSON：{\"decision\":\"accept|minor_revision|major_revision|reject\","
                "\"summary\":str,\"reason\":str}"
            ),
            required=["decision", "summary"],
        )

        decision = self._final_decision(editor, issues, mean_score, request.revision_round)

        report_md = self._render_report(
            request, reviewer_reports, issues, editor, decision, mean_score, errors
        )
        report_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="REVIEW_REPORT",
            filename="review_report.md",
            content=report_md,
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )
        decision_ref = await context.artifacts.put_text(
            project_id=request.project_id,
            artifact_type="REVIEW_DECISION",
            filename="review_decision.json",
            content=json.dumps(
                {
                    "decision": decision.value,
                    "editor": editor,
                    "mean_score": mean_score,
                    "issues": issues,
                    "revision_round": request.revision_round,
                },
                ensure_ascii=False,
                indent=2,
            ),
            created_by_module=self.manifest.module_id,
            created_by_run=request.run_id,
        )

        revision_tasks = (
            self._build_tasks(issues, request.run_id, request.input_artifacts)
            if decision
            in (ReviewDecision.MAJOR_REVISION, ReviewDecision.MINOR_REVISION)
            else []
        )
        status = (
            ModuleStatus.NEEDS_REVISION
            if decision
            in (ReviewDecision.MAJOR_REVISION, ReviewDecision.MINOR_REVISION)
            else ModuleStatus.COMPLETED
        )

        findings = [
            Finding(
                category="review",
                severity="info" if decision is ReviewDecision.ACCEPT else "major",
                description=f"审稿决定：{decision.value}；{editor.get('summary', '')}"[:500],
                evidence_artifact_ids=[report_ref.artifact_id, decision_ref.artifact_id],
                confidence=min(1.0, max(0.1, mean_score)),
                requires_action=bool(revision_tasks),
            )
        ]

        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=self.manifest.module_id,
            status=status,
            output_artifacts=[report_ref, decision_ref],
            findings=findings,
            revision_tasks=revision_tasks,
            review_decision=decision,
            metrics={
                "decision": decision.value,
                "mean_score": round(mean_score, 3),
                "issue_count": len(issues),
                "critical": sum(1 for i in issues if i["severity"] == "critical"),
                "reviewer_errors": errors,
                "revision_round": request.revision_round,
            },
            summary=f"REVIEW 完成：{decision.value}，问题 {len(issues)} 条，均分 {mean_score:.2f}",
        )

    # ------------------------------------------------------------------ 内部
    @staticmethod
    def _normalize_issues(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
        issues: list[dict[str, Any]] = []
        seen: set[str] = set()
        for report in reports:
            for raw in report.get("issues", []) or []:
                category = str(raw.get("category", "")).strip()
                if category not in CATEGORY_TO_MODULE:
                    continue
                severity = str(raw.get("severity", "minor")).lower()
                if severity not in SEVERITY_RANK:
                    severity = "minor"
                description = str(raw.get("description", "")).strip()[:500]
                if not description:
                    continue
                key = f"{category}|{description[:60]}"
                if key in seen:
                    continue
                seen.add(key)
                issues.append(
                    {
                        "category": category,
                        "severity": severity,
                        "description": description,
                        "required_action": str(raw.get("required_action", "")).strip()[:300]
                        or "按审稿意见修改并给出证据",
                        "target_module": CATEGORY_TO_MODULE[category],
                    }
                )
        issues.sort(key=lambda item: -SEVERITY_RANK[item["severity"]])
        return issues

    @staticmethod
    def _final_decision(
        editor: dict[str, Any],
        issues: list[dict[str, Any]],
        mean_score: float,
        revision_round: int,
    ) -> ReviewDecision:
        try:
            proposed = ReviewDecision(str(editor.get("decision", "")).lower())
        except ValueError:
            proposed = ReviewDecision.MAJOR_REVISION

        critical = [i for i in issues if i["severity"] == "critical"]
        major = [i for i in issues if i["severity"] == "major"]

        if proposed is ReviewDecision.REJECT:
            return ReviewDecision.REJECT
        if critical:
            return ReviewDecision.MAJOR_REVISION
        if mean_score < 0.55:
            return ReviewDecision.MAJOR_REVISION
        if major and revision_round == 0:
            return ReviewDecision.MAJOR_REVISION
        if major:
            return ReviewDecision.MINOR_REVISION
        # 只剩 minor 问题且评分达标：视为达到可交付标准，不再阻塞闭环
        if mean_score >= 0.6:
            return ReviewDecision.ACCEPT
        if proposed is ReviewDecision.MINOR_REVISION:
            return ReviewDecision.MINOR_REVISION
        return ReviewDecision.ACCEPT

    @staticmethod
    def _build_tasks(
        issues: list[dict[str, Any]], run_id: str, input_refs: Any
    ) -> list[RevisionTask]:
        tasks: list[RevisionTask] = []
        for issue in issues[:3]:
            if SEVERITY_RANK[issue["severity"]] < 2:
                continue
            tasks.append(
                RevisionTask(
                    target_module=issue["target_module"],
                    issue_category=issue["category"],
                    priority=PRIORITY[SEVERITY_RANK[issue["severity"]]],  # type: ignore[arg-type]
                    description=issue["description"],
                    required_action=issue["required_action"],
                    acceptance_criteria=[
                        issue["required_action"],
                        "修改后的材料中能定位到对应证据",
                    ],
                    source_run_id=run_id,
                    source_artifact_ids=[ref.artifact_id for ref in input_refs],
                )
            )
        return tasks

    @staticmethod
    def _render_report(
        request: ModuleRequest,
        reviews: list[dict[str, Any]],
        issues: list[dict[str, Any]],
        editor: dict[str, Any],
        decision: ReviewDecision,
        mean_score: float,
        errors: list[str],
    ) -> str:
        lines = [
            "# Review Report",
            "",
            f"- 稿件输入：{', '.join(a.artifact_id for a in request.input_artifacts) or '无'}",
            f"- 修改轮次：{request.revision_round}",
            f"- 平均分：{mean_score:.2f}",
            f"- 决定：**{decision.value}**",
            "",
            "## 审稿人意见",
        ]
        for review in reviews:
            lines += [
                f"### {review.get('dimension', 'unknown')}（score={review.get('score')}）",
                str(review.get("summary", ""))[:600],
                "",
                "| 类别 | 严重度 | 问题 | 要求 |",
                "|---|---|---|---|",
            ]
            for issue in review.get("issues", []) or []:
                lines.append(
                    f"| {issue.get('category')} | {issue.get('severity')} | "
                    f"{str(issue.get('description', ''))[:120]} | "
                    f"{str(issue.get('required_action', ''))[:80]} |"
                )
            lines.append("")
        lines += ["## 汇总问题", "| 类别 | 严重度 | 目标模块 | 问题 |", "|---|---|---|---|"]
        for issue in issues:
            lines.append(
                f"| {issue['category']} | {issue['severity']} | {issue['target_module']} | "
                f"{issue['description'][:120]} |"
            )
        lines += ["", f"## 主编意见\n{editor.get('summary', '')}\n\n{editor.get('reason', '')}"]
        if errors:
            lines += ["", "## 审稿异常", *[f"- {e}" for e in errors]]
        return "\n".join(lines) + "\n"
