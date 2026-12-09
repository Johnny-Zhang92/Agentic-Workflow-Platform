"""状态迁移：所有 Project / ModuleRun / RevisionTask 状态变化必须经过这里。

任何未在迁移表中声明的迁移都会抛 StateTransitionError，Agent 不能直接改状态。
"""

from __future__ import annotations

from typing import Any

from arp_lite.core.contracts import ModuleStatus, ProjectStatus
from arp_lite.core.exceptions import StateTransitionError
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore

MODULE_PROGRESS = "MODULE_PROGRESS"

PROJECT_TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"IDEA_RUNNING", "RESEARCH_RUNNING", "WRITING_RUNNING", "REVIEW_RUNNING", "CANCELLED"},
    "IDEA_RUNNING": {"WAITING_IDEA_APPROVAL", "RESEARCH_RUNNING", "REVISION_PENDING", "HUMAN_DECISION", "FAILED", "CANCELLED"},
    "WAITING_IDEA_APPROVAL": {"RESEARCH_RUNNING", "IDEA_RUNNING", "HUMAN_DECISION", "CANCELLED"},
    "RESEARCH_RUNNING": {"WAITING_RESEARCH_APPROVAL", "WRITING_RUNNING", "REVISION_PENDING", "HUMAN_DECISION", "FAILED", "CANCELLED"},
    "WAITING_RESEARCH_APPROVAL": {"WRITING_RUNNING", "RESEARCH_RUNNING", "HUMAN_DECISION", "CANCELLED"},
    "WRITING_RUNNING": {"REVIEW_RUNNING", "REVISION_PENDING", "HUMAN_DECISION", "FAILED", "CANCELLED"},
    "REVIEW_RUNNING": {"COMPLETED", "REVISION_PENDING", "HUMAN_DECISION", "FAILED", "CANCELLED"},
    "REVISION_PENDING": {"IDEA_RUNNING", "RESEARCH_RUNNING", "WRITING_RUNNING", "REVIEW_RUNNING", "HUMAN_DECISION", "COMPLETED", "CANCELLED"},
    "HUMAN_DECISION": {"IDEA_RUNNING", "RESEARCH_RUNNING", "WRITING_RUNNING", "REVIEW_RUNNING", "REVISION_PENDING", "COMPLETED", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    # 失败后允许显式续跑（resume）：迁移会记入 history 与事件流
    "FAILED": {"IDEA_RUNNING", "RESEARCH_RUNNING", "WRITING_RUNNING", "REVIEW_RUNNING", "CANCELLED"},
    "CANCELLED": set(),
}

RUN_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"RUNNING", "CANCELLED"},
    "RUNNING": {"COMPLETED", "NEEDS_REVISION", "BLOCKED", "FAILED", "CANCELLED"},
}

TASK_TRANSITIONS: dict[str, set[str]] = {
    "PENDING": {"ASSIGNED", "CANCELLED"},
    "ASSIGNED": {"RUNNING", "CANCELLED"},
    "RUNNING": {"COMPLETED", "FAILED", "BLOCKED", "RETRY_PENDING"},
    "RETRY_PENDING": {"RUNNING", "CANCELLED"},
}


def assert_transition(current: str, target: str, table: dict[str, set[str]], *, kind: str) -> None:
    allowed = table.get(current)
    if allowed is None:
        raise StateTransitionError(f"{kind} 状态未定义：{current}")
    if target not in allowed:
        raise StateTransitionError(
            f"{kind} 非法迁移：{current} -> {target}；允许 {sorted(allowed)}"
        )


class StateMachine:
    def __init__(self, state: StateStore, events: EventStore) -> None:
        self.state = state
        self.events = events

    def transition_project(
        self,
        project: dict[str, Any],
        target: ProjectStatus | str,
        *,
        reason: str = "",
        run_id: str | None = None,
    ) -> dict[str, Any]:
        target_value = target.value if isinstance(target, ProjectStatus) else target
        current = project["status"]
        assert_transition(current, target_value, PROJECT_TRANSITIONS, kind="Project")
        project["status"] = target_value
        project.setdefault("history", []).append(
            {"from": current, "to": target_value, "reason": reason, "run_id": run_id}
        )
        self.state.save_project(project)
        self.events.emit(
            "MODULE_PROGRESS",
            project_id=project["project_id"],
            run_id=run_id,
            payload={"scope": "project", "from": current, "to": target_value, "reason": reason},
        )
        return project

    def transition_run(self, current: str, target: ModuleStatus | str) -> str:
        target_value = target.value if isinstance(target, ModuleStatus) else target
        assert_transition(current, target_value, RUN_TRANSITIONS, kind="ModuleRun")
        return target_value

    def transition_task(self, current: str, target: str) -> str:
        assert_transition(current, target, TASK_TRANSITIONS, kind="RevisionTask")
        return target


def status_after(module_id: str, running: bool = True) -> ProjectStatus:
    """模块开始/完成对应的项目状态（供 Orchestrator 使用）。"""
    mapping = {
        "IDEA": (ProjectStatus.IDEA_RUNNING, ProjectStatus.WAITING_IDEA_APPROVAL),
        "RESEARCH": (ProjectStatus.RESEARCH_RUNNING, ProjectStatus.WAITING_RESEARCH_APPROVAL),
        "WRITING": (ProjectStatus.WRITING_RUNNING, ProjectStatus.REVIEW_RUNNING),
        "REVIEW": (ProjectStatus.REVIEW_RUNNING, ProjectStatus.REVIEW_RUNNING),
    }
    return mapping[module_id][0 if running else 1]
