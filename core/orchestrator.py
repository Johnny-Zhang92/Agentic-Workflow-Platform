"""平台级编排：显式状态机 + 人工审批门禁 + Revision 路由 + 幂等执行。"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select

from core.contracts import (
    PLUGIN_IDS,
    ArtifactRef,
    PluginResult,
    PluginStatus,
    RevisionStatus,
    RevisionTask,
    RunStatus,
    Stage,
    new_id,
)
from core.db import Approval, Project, RevisionRow, Run, utcnow
from core.events import EventBus
from core.plugin_registry import PluginRegistry
from core.plugin_runtime import PluginRuntime
from core.settings import Settings

# 阶段 -> 插件
STAGE_PLUGIN = {
    Stage.IDEA: "arp.idea",
    Stage.RESEARCH: "arp.research",
    Stage.WRITING: "arp.writing",
    Stage.REVIEW: "arp.review",
}

# 问题类别 -> 目标插件（与契约冻结 §5 路由表一致）
REVISION_ROUTES: dict[str, str] = {
    "idea_novelty": "arp.idea",
    "idea_scope": "arp.idea",
    "related_work": "arp.idea",
    "method_error": "arp.research",
    "algorithm_error": "arp.research",
    "missing_baseline": "arp.research",
    "experiment_support": "arp.research",
    "paper_structure": "arp.writing",
    "figure_inconsistency": "arp.writing",
    "citation_error": "arp.writing",
}

RUN_TRANSITIONS: dict[str, set[str]] = {
    "CREATED": {"IDEA_RUNNING", "CANCELLED"},
    "IDEA_RUNNING": {"WAITING_IDEA_APPROVAL", "FAILED_RETRYABLE", "FAILED_TERMINAL", "HUMAN_REVIEW_REQUIRED"},
    "WAITING_IDEA_APPROVAL": {"IDEA_RUNNING", "RESEARCH_RUNNING", "CANCELLED", "HUMAN_REVIEW_REQUIRED"},
    "RESEARCH_RUNNING": {"WAITING_EXPERIMENT_APPROVAL", "WAITING_RESEARCH_APPROVAL", "FAILED_RETRYABLE", "FAILED_TERMINAL"},
    "WAITING_EXPERIMENT_APPROVAL": {"RESEARCH_RUNNING", "EXPERIMENT_RUNNING", "CANCELLED"},
    "EXPERIMENT_RUNNING": {"WAITING_RESEARCH_APPROVAL", "FAILED_RETRYABLE", "FAILED_TERMINAL"},
    "WAITING_RESEARCH_APPROVAL": {"RESEARCH_RUNNING", "WRITING_RUNNING", "CANCELLED"},
    "WRITING_RUNNING": {"REVIEW_RUNNING", "FAILED_RETRYABLE", "FAILED_TERMINAL"},
    "REVIEW_RUNNING": {"REVISION_REQUIRED", "FINAL_APPROVAL", "HUMAN_REVIEW_REQUIRED", "FAILED_RETRYABLE"},
    "REVISION_REQUIRED": {"REVISION_RUNNING", "HUMAN_REVIEW_REQUIRED"},
    "REVISION_RUNNING": {"REVIEW_RUNNING", "FAILED_RETRYABLE", "HUMAN_REVIEW_REQUIRED"},
    "FINAL_APPROVAL": {"COMPLETED", "REVISION_REQUIRED", "CANCELLED"},
    "COMPLETED": set(),
    "FAILED_RETRYABLE": {"HUMAN_REVIEW_REQUIRED", "CANCELLED"},
    "FAILED_TERMINAL": set(),
    "HUMAN_REVIEW_REQUIRED": {"CANCELLED"},
    "PAUSED": set(),
    "CANCELLED": set(),
}


class OrchestratorError(RuntimeError):
    pass


@dataclass
class _RunContext:
    run_id: str
    project_id: str
    artifacts: dict[str, list[ArtifactRef]] = field(default_factory=dict)
    revision_round: int = 0


class ResearchOrchestrator:
    def __init__(
        self,
        settings: Settings,
        registry: PluginRegistry,
        runtime: PluginRuntime,
        events: EventBus,
        session_factory,
        artifact_store,
    ) -> None:
        self.settings = settings
        self.registry = registry
        self.runtime = runtime
        self.events = events
        self.session_factory = session_factory
        self.artifact_store = artifact_store
        self._threads: dict[str, threading.Thread] = {}

    # ================================================================== 对外
    def start(self, project_id: str) -> str:
        with self.session_factory() as session:
            run = Run(
                id=new_id("run"),
                project_id=project_id,
                status=RunStatus.CREATED.value,
                current_stage="",
                revision_round=0,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            session.add(run)
            project = session.get(Project, project_id)
            if project is None:
                raise OrchestratorError(f"项目不存在：{project_id}")
            project.status = "RUNNING"
            project.updated_at = utcnow()
            session.commit()
            run_id = run.id
        thread = threading.Thread(target=self._safe_execute, args=(run_id,), daemon=True)
        self._threads[run_id] = thread
        thread.start()
        return run_id

    def approve(self, run_id: str, stage: str, decision: str, note: str = "") -> dict:
        if decision not in {"approve", "reject"}:
            raise OrchestratorError("decision 只能是 approve / reject")
        with self.session_factory() as session:
            approval = Approval(
                approval_id=new_id("appr"),
                project_id=session.get(Run, run_id).project_id if session.get(Run, run_id) else "",
                run_id=run_id,
                stage=stage,
                decision=decision,
                note=note,
                created_at=utcnow(),
            )
            session.add(approval)
            session.commit()
            data = {
                "approval_id": approval.approval_id,
                "run_id": run_id,
                "stage": stage,
                "decision": decision,
                "note": note,
            }
        project_id = self._project_of(run_id)
        self.events.emit(
            "approval.resolved",
            project_id=project_id,
            run_id=run_id,
            stage=stage,
            payload={"decision": decision, "note": note},
        )
        return data

    # ================================================================== 内部
    def _safe_execute(self, run_id: str) -> None:
        try:
            self._execute(run_id)
        except Exception as exc:  # noqa: BLE001
            self._fail(run_id, RunStatus.FAILED_TERMINAL, f"orchestrator error: {type(exc).__name__}: {exc}")

    def _execute(self, run: str) -> None:
        ctx = _RunContext(run_id=run, project_id=self._project_of(run))
        self._transition(run, RunStatus.IDEA_RUNNING, Stage.IDEA)

        # ---------------- IDEA
        idea_result = self._run_stage(ctx, Stage.IDEA, input_refs=[])
        if not self._ok(ctx, idea_result):
            return
        self._transition(run, RunStatus.WAITING_IDEA_APPROVAL, Stage.IDEA)
        if not self._await_gate(ctx, "IDEA"):
            return
        if not self._last_decision(run, "IDEA"):
            self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.IDEA)
            return

        # ---------------- RESEARCH
        self._transition(run, RunStatus.RESEARCH_RUNNING, Stage.RESEARCH)
        research_result = self._run_stage(
            ctx, Stage.RESEARCH, input_refs=ctx.artifacts.get("IDEA", [])
        )
        if not self._ok(ctx, research_result):
            return
        self._transition(run, RunStatus.WAITING_RESEARCH_APPROVAL, Stage.RESEARCH)
        if not self._await_gate(ctx, "RESEARCH"):
            return
        if not self._last_decision(run, "RESEARCH"):
            self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.RESEARCH)
            return

        # ---------------- WRITING -> REVIEW（可能多轮 revision）
        first_pass = True
        review_tasks: list[RevisionTask] = []
        while True:
            if first_pass:
                self._transition(run, RunStatus.WRITING_RUNNING, Stage.WRITING)
                writing_result = self._run_stage(
                    ctx, Stage.WRITING, input_refs=ctx.artifacts.get("RESEARCH", [])
                )
                if not self._ok(ctx, writing_result):
                    return
                first_pass = False

            self._transition(run, RunStatus.REVIEW_RUNNING, Stage.REVIEW)
            review_result = self._run_stage(
                ctx,
                Stage.REVIEW,
                input_refs=ctx.artifacts.get("WRITING", []) + ctx.artifacts.get("RESEARCH", []),
                revision_tasks=review_tasks or None,
            )
            if not self._ok(ctx, review_result):
                return

            decision = (review_result.metrics or {}).get("decision", "")
            self.events.emit(
                "review.decision",
                project_id=ctx.project_id,
                run_id=run,
                stage="REVIEW",
                payload={"decision": decision},
            )
            if decision == "ACCEPT":
                self._transition(run, RunStatus.FINAL_APPROVAL, Stage.REVIEW)
                if not self._await_gate(ctx, "FINAL"):
                    return
                if self._last_decision(run, "FINAL"):
                    self._transition(run, RunStatus.COMPLETED, Stage.REVIEW)
                else:
                    self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.REVIEW)
                return
            if decision == "REJECT":
                self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.REVIEW)
                return

            if ctx.revision_round >= self.settings.max_revisions:
                self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.REVIEW)
                return
            tasks = self._persist_revisions(ctx, review_result)
            review_tasks = tasks
            if not tasks:
                self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.REVIEW)
                return
            ctx.revision_round += 1
            with self.session_factory() as session:
                row = session.get(Run, run)
                if row:
                    row.revision_round = ctx.revision_round
                    session.commit()
            self._transition(run, RunStatus.REVISION_REQUIRED, Stage.REVIEW)
            self._transition(run, RunStatus.REVISION_RUNNING, Stage.REVIEW)
            for target_plugin in sorted({task.target_plugin_id for task in tasks}):
                stage = Stage(
                    {v: k for k, v in STAGE_PLUGIN.items()}[target_plugin]
                )
                result = self._run_stage(
                    ctx,
                    stage,
                    input_refs=self._inputs_for(stage, ctx),
                    revision_tasks=[t for t in tasks if t.target_plugin_id == target_plugin],
                )
                if not self._ok(ctx, result):
                    return
            for task in tasks:
                self._mark_revision(task.revision_id, "RESOLVED")

    # ------------------------------------------------------------------ 执行
    def _run_stage(
        self,
        ctx: _RunContext,
        stage: Stage,
        *,
        input_refs: list[ArtifactRef],
        revision_tasks: list[RevisionTask] | None = None,
    ) -> PluginResult:
        plugin_id = STAGE_PLUGIN[stage]
        loaded = self.registry.get(plugin_id)
        result = self.runtime.execute(
            project_id=ctx.project_id,
            run_id=ctx.run_id,
            stage=stage,
            loaded=loaded,
            input_artifacts=input_refs,
            task_description=self._task_description(ctx, stage),
            revision_tasks=revision_tasks,
        )
        if result.status is PluginStatus.COMPLETED:
            ctx.artifacts[stage.value] = list(result.artifacts)
        return result

    def _inputs_for(self, stage: Stage, ctx: _RunContext) -> list[ArtifactRef]:
        if stage is Stage.RESEARCH:
            return list(ctx.artifacts.get("IDEA", []))
        if stage is Stage.WRITING:
            return list(ctx.artifacts.get("RESEARCH", []))
        if stage is Stage.REVIEW:
            return list(ctx.artifacts.get("WRITING", [])) + list(ctx.artifacts.get("RESEARCH", []))
        return []

    def _task_description(self, ctx: _RunContext, stage: Stage) -> str:
        with self.session_factory() as session:
            project = session.get(Project, ctx.project_id)
        idea = project.idea if project else ""
        background = project.background if project else ""
        mapping = {
            Stage.IDEA: f"研究想法：{idea}\n研究背景：{background}",
            Stage.RESEARCH: f"基于已确认的研究方案设计并执行实验。研究想法：{idea}",
            Stage.WRITING: "根据真实实验材料撰写论文，引用只能来自教师语料。",
            Stage.REVIEW: "对稿件进行多维度模拟审稿并给出决定与修改任务。",
        }
        return mapping[stage]

    # ------------------------------------------------------------------ 审核
    def _await_gate(self, ctx: _RunContext, stage: str) -> bool:
        self.events.emit(
            "approval.required",
            project_id=ctx.project_id,
            run_id=ctx.run_id,
            stage=stage,
            payload={"stage": stage},
        )
        deadline = time.time() + self.settings.gate_timeout_seconds
        while time.time() < deadline:
            with self.session_factory() as session:
                run = session.get(Run, ctx.run_id)
                if run and run.status == RunStatus.CANCELLED.value:
                    return False
                approval = session.scalar(
                    select(Approval)
                    .where(Approval.run_id == ctx.run_id, Approval.stage == stage)
                    .order_by(Approval.pk.desc())
                )
                if approval is not None:
                    return True
            time.sleep(1.0)
        self._transition(ctx.run_id, RunStatus.HUMAN_REVIEW_REQUIRED, None, reason="审批超时")
        return False

    def _last_decision(self, run_id: str, stage: str) -> bool:
        with self.session_factory() as session:
            approval = session.scalar(
                select(Approval)
                .where(Approval.run_id == run_id, Approval.stage == stage)
                .order_by(Approval.pk.desc())
            )
            return bool(approval and approval.decision == "approve")

    def _persist_revisions(self, ctx: _RunContext, review: PluginResult) -> list[RevisionTask]:
        tasks: list[RevisionTask] = []
        with self.session_factory() as session:
            for task in review.revision_tasks:
                target = REVISION_ROUTES.get(task.issue_category)
                if target is None:
                    continue
                if task.target_plugin_id not in PLUGIN_IDS:
                    continue
                row = RevisionRow(
                    revision_id=task.revision_id,
                    project_id=ctx.project_id,
                    run_id=ctx.run_id,
                    source_run_id=review.run_id,
                    source_review_id=review.action_id,
                    target_plugin_id=target,
                    issue_category=task.issue_category,
                    severity=task.severity,
                    description=task.description,
                    evidence_refs=task.evidence_refs,
                    required_actions=task.required_actions,
                    acceptance_criteria=task.acceptance_criteria,
                    status=RevisionStatus.OPEN.value,
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
                session.add(row)
                tasks.append(task.model_copy(update={"target_plugin_id": target}))
            session.commit()
        for task in tasks:
            self.events.emit(
                "revision.created",
                project_id=ctx.project_id,
                run_id=ctx.run_id,
                stage="REVIEW",
                payload={"revision_id": task.revision_id, "target": task.target_plugin_id},
            )
        return tasks

    def _mark_revision(self, revision_id: str, status: str) -> None:
        with self.session_factory() as session:
            row = session.query(RevisionRow).filter_by(revision_id=revision_id).first()
            if row:
                row.status = status
                row.updated_at = utcnow()
                session.commit()

    # ------------------------------------------------------------------ 状态
    def _transition(self, run_id: str, target: RunStatus, stage: Stage | None, reason: str = "") -> None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                return
            current = run.status
            allowed = RUN_TRANSITIONS.get(current, set())
            if target.value not in allowed and current != target.value:
                raise OrchestratorError(f"非法 Run 状态迁移：{current} -> {target.value}")
            run.status = target.value
            if stage is not None:
                run.current_stage = stage.value
            run.updated_at = utcnow()
            project = session.get(Project, run.project_id)
            if project is not None:
                project.status = target.value
                project.updated_at = utcnow()
            session.commit()
        project_id = self._project_of(run_id)
        payload = {"from": current, "to": target.value, "reason": reason}
        if target is RunStatus.COMPLETED:
            self.events.emit("run.completed", project_id=project_id, run_id=run_id, payload=payload)
        elif target.value.startswith("FAILED") or target is RunStatus.HUMAN_REVIEW_REQUIRED:
            self.events.emit("run.failed", project_id=project_id, run_id=run_id, payload=payload)
        else:
            self.events.emit("run.started", project_id=project_id, run_id=run_id, payload=payload)

    def _ok(self, ctx: _RunContext, result: PluginResult) -> bool:
        if result.status is PluginStatus.COMPLETED:
            return True
        if result.status is PluginStatus.NEEDS_USER_INPUT:
            self._transition(ctx.run_id, RunStatus.HUMAN_REVIEW_REQUIRED, None, "插件请求人工输入")
            return False
        self._fail(ctx.run_id, RunStatus.FAILED_RETRYABLE, result.error_message or result.status.value)
        return False

    def _fail(self, run_id: str, status: RunStatus, reason: str) -> None:
        try:
            self._transition(run_id, status, None, reason)
        except OrchestratorError:
            pass
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run:
                run.error = reason[:1000]
                session.commit()

    def _project_of(self, run_id: str) -> str:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            return run.project_id if run else ""
