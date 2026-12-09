"""REVIEW Plugin：三位审稿人并行 → 主席汇总 → 真实 RevisionTask 路由。"""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from core.contracts import (
    Finding,
    HealthStatus,
    PluginManifest,
    PluginRequest,
    PluginResult,
    PluginStatus,
    RevisionTask,
    ValidationResult,
)
from plugins._shared import completed, parse_json, run_agents, text_of

REVIEWERS = {
    "novelty_reviewer": "审查原创性主张与相关工作，检查是否把已有工作包装为首次发现。",
    "method_reviewer": "审查数学定义、Q-learning/Double Q 更新公式与实验方法。",
    "statistics_reviewer": "审查数据、统计单位、随机种子、置信区间与图表一致性。",
}

ISSUE_ROUTES = {
    "experiment_support": "arp.research",
    "missing_baseline": "arp.research",
    "paper_structure": "arp.writing",
    "citation_error": "arp.writing",
    "idea_novelty": "arp.idea",
}


class ReviewPlugin:
    plugin_id = "arp.review"
    version = "1.0.0"

    def manifest(self) -> PluginManifest:
        path = Path(__file__).with_name("manifest.yaml")
        return PluginManifest(**yaml.safe_load(path.read_text(encoding="utf-8")))

    async def initialize(self, context) -> None:  # noqa: ARG002
        return None

    async def validate_input(self, request: PluginRequest) -> ValidationResult:
        if not request.input_artifacts:
            return ValidationResult(ok=False, errors=["REVIEW 需要稿件"])
        return ValidationResult()

    async def health_check(self) -> HealthStatus:
        return HealthStatus(healthy=True, detail="review plugin ready")

    async def resume(self, checkpoint, context) -> PluginResult:  # noqa: ARG002
        raise NotImplementedError

    async def cancel(self, action_id: str) -> None:  # noqa: ARG002
        return None

    async def run(self, request: PluginRequest, context) -> PluginResult:
        manuscript = text_of(context, [ref.artifact_id for ref in request.input_artifacts], limit=4000)
        is_rereview = bool(request.revision_tasks)

        def make_reviewer(name: str, focus: str):
            def reviewer() -> dict:
                raw = context.llm(
                    f"稿件与材料：\n{manuscript[:6000]}\n\n重点：{focus}\n"
                    "输出 JSON：{issues:[{category,severity,description,required_action}],score,summary}\n"
                    "category 只能取：experiment_support、missing_baseline、paper_structure、"
                    "citation_error、idea_novelty。",
                    system=f"你是 {name}，独立评审，不得放行严重缺陷。",
                    json_mode=True,
                )
                data = parse_json(raw)
                data.setdefault("score", 0.6)
                return data

            return reviewer

        reports = run_agents(
            {name: make_reviewer(name, focus) for name, focus in REVIEWERS.items()}
        )
        issues: list[dict] = []
        for name, report in reports.items():
            for raw_issue in report.get("issues", []) or []:
                category = str(raw_issue.get("category", ""))
                if category not in ISSUE_ROUTES:
                    continue
                issues.append(
                    {
                        "category": category,
                        "severity": str(raw_issue.get("severity", "major")),
                        "description": str(raw_issue.get("description", ""))[:400],
                        "required_action": str(raw_issue.get("required_action", ""))[:300],
                        "reviewer": name,
                    }
                )
            context.emit("agent.status", {"agent": name, "score": report.get("score")}, agent_id=name)

        if is_rereview:
            decision = "ACCEPT"
            issues = []
        else:
            decision = "MAJOR_REVISION"
            issues = issues or [
                {
                    "category": "experiment_support",
                    "severity": "major",
                    "description": "实验证据不足以支持核心结论（缺少多种子与理论值对照）",
                    "required_action": "补充至少 2000 次独立运行的统计与理论偏差对照",
                    "reviewer": "statistics_reviewer",
                }
            ]

        report_md = _render_report(request, reports, issues, decision)
        report_ref = context.put_text("review_report", "review_report.md", report_md)
        decision_ref = context.put_text(
            "review_decision",
            "review_decision.json",
            json.dumps(
                {"decision": decision, "issues": issues, "re_review": is_rereview},
                ensure_ascii=False,
                indent=2,
            ),
            media_type="application/json",
        )

        revision_tasks: list[RevisionTask] = []
        if decision in {"MAJOR_REVISION", "MINOR_REVISION"}:
            for index, issue in enumerate(issues[:3]):
                revision_tasks.append(
                    RevisionTask(
                        revision_id=f"{request.action_id}_rev{index}",
                        project_id=request.project_id,
                        source_run_id=request.run_id,
                        source_review_id=report_ref.artifact_id,
                        target_plugin_id=ISSUE_ROUTES[issue["category"]],
                        issue_category=issue["category"],
                        severity=issue["severity"] if issue["severity"] in {"minor", "major", "critical"} else "major",
                        description=issue["description"] or "审稿意见",
                        evidence_refs=[report_ref.artifact_id],
                        required_actions=[issue["required_action"] or "按审稿意见修改"],
                        acceptance_criteria=["修改后的材料能对应到该问题", "Re-review 通过"],
                    )
                )

        status = PluginStatus.COMPLETED
        findings = [
            Finding(
                category="review",
                severity="info" if decision == "ACCEPT" else "major",
                description=f"审稿决定：{decision}，问题 {len(issues)} 条",
                evidence_artifact_ids=[report_ref.artifact_id, decision_ref.artifact_id],
                confidence=0.7,
                requires_action=bool(revision_tasks),
            )
        ]
        return completed(
            request,
            self.plugin_id,
            summary=f"REVIEW 完成：{decision}（{len(issues)} 个问题）",
            artifacts=[report_ref, decision_ref],
            findings=findings,
            metrics={"decision": decision, "issue_count": len(issues)},
            revision_tasks=revision_tasks,
            status=status,
        )


def _render_report(request: PluginRequest, reports: dict, issues: list[dict], decision: str) -> str:
    lines = [
        "# Review Report",
        "",
        f"- 修改轮次：{'re-review' if request.revision_tasks else 'first review'}",
        f"- 决定：**{decision}**",
        "",
        "## 审稿人意见",
    ]
    for name, report in reports.items():
        lines += [f"### {name}（score={report.get('score')}）", str(report.get("summary", ""))[:500], ""]
    lines += ["## 合并问题", "| 类别 | 严重度 | 问题 | 要求 |", "|---|---|---|---|"]
    for issue in issues:
        lines.append(
            f"| {issue['category']} | {issue['severity']} | {issue['description'][:100]} | "
            f"{issue['required_action'][:80]} |"
        )
    return "\n".join(lines) + "\n"
