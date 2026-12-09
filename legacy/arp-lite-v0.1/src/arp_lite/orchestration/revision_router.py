"""Revision Router：把审稿问题转换成受控的修改任务并路由到目标模块。

路由表由教师维护（configs/revision_rules.yaml）。Agent 可以建议目标模块，
但最终必须通过规则校验；非法 target_module 一律拒绝。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from arp_lite.core.contracts import (
    MODULE_IDS,
    Finding,
    ModuleResult,
    ReviewDecision,
    RevisionTask,
)
from arp_lite.core.exceptions import ContractViolation, RevisionLimitReached
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore

HUMAN_DECISION = "HUMAN_DECISION"


class RevisionRouter:
    def __init__(
        self,
        state: StateStore,
        events: EventStore,
        *,
        rules_path: Path | str,
        max_rounds: int = 2,
        max_task_attempts: int = 2,
    ) -> None:
        self.state = state
        self.events = events
        self.max_rounds = max_rounds
        self.max_task_attempts = max_task_attempts
        self._rules: dict[str, set[str]] = {}
        self._priorities: dict[str, str] = {}
        self.default_target: str | None = None
        self._load_rules(Path(rules_path))

    def _load_rules(self, path: Path) -> None:
        if not path.exists():
            raise ContractViolation(f"路由规则文件不存在：{path}")
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for item in data.get("rules", []):
            category = str(item["issue_category"])
            target = str(item["target_module"])
            if target not in MODULE_IDS and target != HUMAN_DECISION:
                raise ContractViolation(f"路由表包含非法目标：{target}")
            self._rules.setdefault(category, set()).add(target)
        self._priorities = {str(k): str(v) for k, v in (data.get("priority_by_severity") or {}).items()}
        default = data.get("default_target")
        self.default_target = str(default) if default else None

    # ---------------------------------------------------------- 校验与路由
    def validate_target(self, issue_category: str, target_module: str) -> str:
        if target_module not in MODULE_IDS:
            raise ContractViolation(
                f"非法 target_module：{target_module!r}；只允许 {MODULE_IDS} 或 {HUMAN_DECISION}"
            )
        allowed = self._rules.get(issue_category)
        if allowed and target_module not in allowed:
            raise ContractViolation(
                f"问题类别 {issue_category!r} 不允许路由到 {target_module}；"
                f"允许 {sorted(allowed)}"
            )
        if not allowed and self.default_target is None:
            raise ContractViolation(
                f"未配置的问题类别：{issue_category!r}，且没有默认目标，需要人工仲裁"
            )
        return target_module

    def route(self, task: RevisionTask) -> str:
        target = self.validate_target(task.issue_category, task.target_module)
        if target == HUMAN_DECISION:
            raise ContractViolation(f"任务 {task.task_id} 需要人工仲裁，不能自动路由")
        return target

    # ------------------------------------------------------------ 任务创建
    def create_tasks(
        self,
        result: ModuleResult,
        *,
        revision_round: int,
    ) -> list[RevisionTask]:
        tasks = list(result.revision_tasks)
        if not tasks:
            tasks = self._tasks_from_findings(result)
        if not tasks:
            raise ContractViolation(
                f"Review 返回 {result.review_decision}，但既没有 RevisionTask 也没有可执行的 Finding"
            )
        for task in tasks:
            self.route(task)
            task.max_attempts = min(task.max_attempts, self.max_task_attempts)
            record = task.model_dump()
            record.update(
                {
                    "project_id": result.project_id,
                    "status": "PENDING",
                    "revision_round": revision_round,
                    "created_at": result.metrics.get("finished_at", ""),
                }
            )
            self.state.save_task(result.project_id, record)
            self.events.emit(
                "REVISION_CREATED",
                project_id=result.project_id,
                run_id=result.run_id,
                payload={
                    "task_id": task.task_id,
                    "target_module": task.target_module,
                    "issue_category": task.issue_category,
                    "round": revision_round,
                },
            )
        return tasks

    def _tasks_from_findings(self, result: ModuleResult) -> list[RevisionTask]:
        tasks: list[RevisionTask] = []
        for finding in result.findings:
            if not finding.requires_action:
                continue
            target = self._rules.get(finding.category)
            if not target:
                continue
            resolved = sorted(t for t in target if t != HUMAN_DECISION)
            if not resolved:
                continue
            tasks.append(
                RevisionTask(
                    target_module=resolved[0],
                    issue_category=finding.category,
                    priority=self._priorities.get(finding.severity, "medium"),  # type: ignore[arg-type]
                    description=finding.description,
                    required_action="按审稿意见修改并补充证据",
                    acceptance_criteria=["问题已修复", "提供可追溯证据"],
                    source_run_id=result.run_id,
                    source_artifact_ids=finding.evidence_artifact_ids,
                    max_attempts=self.max_task_attempts,
                )
            )
        return tasks

    # ------------------------------------------------------------ 轮次控制
    def ensure_round_available(self, project: dict[str, Any]) -> int:
        next_round = int(project.get("revision_round", 0)) + 1
        if next_round > self.max_rounds:
            raise RevisionLimitReached(
                f"已达到最大修改轮数 {self.max_rounds}，停止自动循环，转人工决策"
            )
        return next_round

    @staticmethod
    def decision_needs_revision(decision: ReviewDecision | None) -> bool:
        return decision in (ReviewDecision.MINOR_REVISION, ReviewDecision.MAJOR_REVISION)

    @staticmethod
    def decision_is_accept(decision: ReviewDecision | None) -> bool:
        return decision is ReviewDecision.ACCEPT
