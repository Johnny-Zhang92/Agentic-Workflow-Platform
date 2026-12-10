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
    "WAITING_RESEARCH_APPROVAL": {"RESEARCH_RUNNING", "WRITING_RUNNING", "CANCELLED", "HUMAN_REVIEW_REQUIRED"},
    "WRITING_RUNNING": {"REVIEW_RUNNING", "FAILED_RETRYABLE", "FAILED_TERMINAL"},
    "REVIEW_RUNNING": {
        "REVISION_REQUIRED",
        "FINAL_APPROVAL",
        "HUMAN_REVIEW_REQUIRED",
        "REJECTED_TERMINAL",
        "IDEA_RUNNING",
        "RESEARCH_RUNNING",
        "WRITING_RUNNING",
        "FAILED_RETRYABLE",
    },
    "REVISION_REQUIRED": {"REVISION_RUNNING", "HUMAN_REVIEW_REQUIRED"},
    "REVISION_RUNNING": {"REVIEW_RUNNING", "FAILED_RETRYABLE", "HUMAN_REVIEW_REQUIRED"},
    "FINAL_APPROVAL": {"COMPLETED", "REVISION_REQUIRED", "CANCELLED", "HUMAN_REVIEW_REQUIRED"},
    "COMPLETED": set(),
    "FAILED_RETRYABLE": {"HUMAN_REVIEW_REQUIRED", "CANCELLED"},
    "FAILED_TERMINAL": set(),
    "HUMAN_REVIEW_REQUIRED": {"CANCELLED"},
    "PAUSED": set(),  # V0.2：恢复需 paused_from 字段，见契约 §12（D-03 剩余项）
    "REJECTED_TERMINAL": {"CANCELLED"},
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
    reject_count: int = 0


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
        self._cancel_events: dict[str, threading.Event] = {}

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
        self._cancel_events[run_id] = threading.Event()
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
        # 执行线程已不在（例如 API 重启或门禁超时）时，由审批本身接管后续
        worker = self._threads.get(run_id)
        if worker is None or not worker.is_alive():
            self._continue_after_gate(run_id, stage, decision)
        return data

    def _continue_after_gate(self, run_id: str, stage: str, decision: str) -> None:
        """没有存活执行线程时，根据门禁结果推进或转人工。"""
        if stage == "FINAL":
            target = RunStatus.COMPLETED if decision == "approve" else RunStatus.HUMAN_REVIEW_REQUIRED
            self._transition(run_id, target, Stage.REVIEW, reason="审批接管（无执行线程）")
            return
        if decision != "approve":
            self._transition(
                run_id, RunStatus.HUMAN_REVIEW_REQUIRED, Stage(stage), reason="驳回（无执行线程）"
            )
            return
        next_stage = {"IDEA": "RESEARCH", "RESEARCH": "WRITING"}.get(stage)
        if not next_stage:
            return
        thread = threading.Thread(
            target=self._safe_execute_from, args=(run_id, next_stage), daemon=True
        )
        self._threads[run_id] = thread
        thread.start()

    def recover_orphans(self) -> int:
        """启动时把"运行中但没有执行线程"的 run 标记为可重试，避免永久卡死。

        WAITING_* 与 FINAL_APPROVAL 不在此列：审批本身可以接管（见 approve）。
        """
        live = {
            "IDEA_RUNNING",
            "RESEARCH_RUNNING",
            "WRITING_RUNNING",
            "REVIEW_RUNNING",
            "REVISION_RUNNING",
            "EXPERIMENT_RUNNING",
        }
        recovered = 0
        with self.session_factory() as session:
            rows = session.scalars(select(Run).where(Run.status.in_(live))).all()
            for row in rows:
                row.status = RunStatus.FAILED_RETRYABLE.value
                row.error = "API 重启导致执行线程丢失；可从当前阶段重试"
                recovered += 1
            session.commit()
        return recovered

    # ================================================================== 内部
    def _safe_execute(self, run_id: str) -> None:
        try:
            self._execute(run_id)
        except Exception as exc:  # noqa: BLE001
            self._fail(run_id, RunStatus.FAILED_TERMINAL, f"orchestrator error: {type(exc).__name__}: {exc}")

    def _load_artifacts(self, ctx: _RunContext) -> None:
        """重试时从数据库恢复已产出的 Artifact，供下游阶段作为输入。"""
        from core.db import ArtifactRow

        inverse = {plugin: stage for stage, plugin in STAGE_PLUGIN.items()}
        with self.session_factory() as session:
            rows = session.scalars(
                select(ArtifactRow)
                .where(ArtifactRow.project_id == ctx.project_id)
                .order_by(ArtifactRow.pk)
            ).all()
        for row in rows:
            stage = inverse.get(row.created_by_plugin)
            if stage is None:
                continue
            ctx.artifacts.setdefault(stage.value, []).append(ArtifactRef(**row.to_ref()))

    def _safe_execute_from(self, run_id: str, stage: str) -> None:
        try:
            ctx = _RunContext(run_id=run_id, project_id=self._project_of(run_id))
            self._load_artifacts(ctx)
            if stage == "IDEA":
                if not self._phase_idea(ctx, run_id):
                    return
                if not self._phase_research(ctx, run_id):
                    return
                self._phase_write_review(ctx, run_id)
            elif stage == "RESEARCH":
                if not self._phase_research(ctx, run_id):
                    return
                self._phase_write_review(ctx, run_id)
            else:
                self._phase_write_review(ctx, run_id)
        except Exception as exc:  # noqa: BLE001
            self._fail(
                run_id,
                RunStatus.FAILED_TERMINAL,
                f"retry error: {type(exc).__name__}: {exc}",
            )

    def retry(self, run_id: str) -> dict:
        """FAILED_RETRYABLE → 从失败阶段重跑，最多 3 次（契约 §12）。"""
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                raise OrchestratorError("运行不存在")
            if run.status != RunStatus.FAILED_RETRYABLE.value:
                raise OrchestratorError(f"只有 FAILED_RETRYABLE 可重试（当前 {run.status}）")
            if run.retry_count >= 3:
                raise OrchestratorError("已重试 3 次，转人工处理")
            run.retry_count += 1
            retry_count = run.retry_count
            stage = run.current_stage or "IDEA"
            run.error = ""
            session.commit()
        target = {
            "IDEA": RunStatus.IDEA_RUNNING,
            "RESEARCH": RunStatus.RESEARCH_RUNNING,
        }.get(stage, RunStatus.WRITING_RUNNING)
        self._transition(run_id, target, Stage(stage))
        thread = threading.Thread(
            target=self._safe_execute_from, args=(run_id, stage), daemon=True
        )
        self._threads[run_id] = thread
        thread.start()
        project_id = self._project_of(run_id)
        self.events.emit(
            "run.started",
            project_id=project_id,
            run_id=run_id,
            payload={"reason": "retry", "stage": stage, "retry_count": retry_count},
        )
        return {"run_id": run_id, "status": target.value, "retry_count": retry_count, "stage": stage}

    def _execute(self, run: str) -> None:
        ctx = _RunContext(run_id=run, project_id=self._project_of(run))
        self._transition(run, RunStatus.IDEA_RUNNING, Stage.IDEA)
        if not self._phase_idea(ctx, run):
            return
        if not self._phase_research(ctx, run):
            return
        self._phase_write_review(ctx, run)

    def _route_reject(self, ctx: _RunContext, run: str, result: PluginResult) -> None:
        """REJECT 路由：按 metrics.reject_route 回退到目标阶段，或终止方向。

        最多允许一次回退；再次 REJECT 交人工复核，避免无界循环。
        """
        route = str((result.metrics or {}).get("reject_route") or "TERMINAL").upper()
        if route not in {"IDEA", "RESEARCH", "WRITING"}:
            self._transition(
                run, RunStatus.REJECTED_TERMINAL, Stage.REVIEW, reason=f"REJECT route={route}"
            )
            return
        if ctx.reject_count >= 1:
            self._transition(
                run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.REVIEW, reason="REJECT 回退超过一次"
            )
            return
        ctx.reject_count += 1
        if route == "IDEA":
            self._transition(run, RunStatus.IDEA_RUNNING, Stage.IDEA, reason="REJECT→IDEA")
            if not self._phase_idea(ctx, run):
                return
            if not self._phase_research(ctx, run):
                return
            self._phase_write_review(ctx, run)
        elif route == "RESEARCH":
            self._transition(run, RunStatus.RESEARCH_RUNNING, Stage.RESEARCH, reason="REJECT→RESEARCH")
            if not self._phase_research(ctx, run):
                return
            self._phase_write_review(ctx, run)
        else:
            self._transition(run, RunStatus.WRITING_RUNNING, Stage.WRITING, reason="REJECT→WRITING")
            self._phase_write_review(ctx, run)

    def _phase_idea(self, ctx: _RunContext, run: str) -> bool:
        idea_result = self._run_stage(ctx, Stage.IDEA, input_refs=[])
        if not self._ok(ctx, idea_result):
            return False
        self._transition(run, RunStatus.WAITING_IDEA_APPROVAL, Stage.IDEA)
        if not self._await_gate(ctx, "IDEA"):
            return False
        if not self._last_decision(run, "IDEA"):
            self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.IDEA)
            return False
        return True

    def _phase_research(self, ctx: _RunContext, run: str) -> bool:
        self._transition(run, RunStatus.RESEARCH_RUNNING, Stage.RESEARCH)
        research_result = self._run_stage(
            ctx, Stage.RESEARCH, input_refs=ctx.artifacts.get("IDEA", [])
        )
        if not self._ok(ctx, research_result):
            return False
        self._transition(run, RunStatus.WAITING_RESEARCH_APPROVAL, Stage.RESEARCH)
        if not self._await_gate(ctx, "RESEARCH"):
            return False
        if not self._last_decision(run, "RESEARCH"):
            self._transition(run, RunStatus.HUMAN_REVIEW_REQUIRED, Stage.RESEARCH)
            return False
        return True

    def _phase_write_review(self, ctx: _RunContext, run: str) -> None:
        first_pass = True
        review_tasks: list[RevisionTask] = []
        while True:
            if self._is_cancelled(run):
                return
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
                self._route_reject(ctx, run, review_result)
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
        if self._is_cancelled(ctx.run_id):
            return PluginResult(
                request_id=f"req_{ctx.run_id}",
                project_id=ctx.project_id,
                run_id=ctx.run_id,
                action_id=f"act_{ctx.run_id}",
                plugin_id=plugin_id,
                status=PluginStatus.CANCELLED,
                summary="用户已取消，阶段未执行",
            )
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
            if self._is_cancelled(ctx.run_id):
                return False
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
    # ================================================================== 暂停/恢复
    def _is_cancelled(self, run_id: str) -> bool:
        event = self._cancel_events.get(run_id)
        return bool(event and event.is_set())

    def cancel(self, run_id: str) -> dict:
        """协作式取消：置位取消信号，执行线程在下一个阶段边界停止。"""
        self._cancel_events.setdefault(run_id, threading.Event()).set()
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                raise OrchestratorError("运行不存在")
            if run.status in self.TERMINAL_STATUSES:
                return {"run_id": run_id, "status": run.status}
            run.status = RunStatus.CANCELLED.value
            run.updated_at = utcnow()
            project = session.get(Project, run.project_id)
            if project is not None:
                project.status = RunStatus.CANCELLED.value
                project.updated_at = utcnow()
            session.commit()
            project_id = run.project_id
        self.events.emit(
            "run.failed",
            project_id=project_id,
            run_id=run_id,
            payload={"reason": "user cancelled"},
        )
        return {"run_id": run_id, "status": "CANCELLED"}

    TERMINAL_STATUSES = {
        "COMPLETED",
        "CANCELLED",
        "FAILED_TERMINAL",
        "REJECTED_TERMINAL",
    }

    def pause(self, run_id: str, note: str = "") -> dict:
        """暂停：记录 paused_from，状态置 PAUSED；执行线程在阶段边界继续时按 paused_from 校验。"""
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                raise OrchestratorError("运行不存在")
            if run.status == RunStatus.PAUSED.value:
                return {"run_id": run_id, "status": run.status, "paused_from": run.paused_from}
            if run.status in self.TERMINAL_STATUSES:
                raise OrchestratorError(f"终态 {run.status} 不能暂停")
            origin = run.status
            run.paused_from = origin
            run.status = RunStatus.PAUSED.value
            run.updated_at = utcnow()
            session.commit()
        self.events.emit(
            "run.paused",
            project_id=self._project_of(run_id),
            run_id=run_id,
            payload={"from": origin, "note": note},
        )
        return {"run_id": run_id, "status": "PAUSED", "paused_from": origin}

    def resume(self, run_id: str) -> dict:
        """恢复到 paused_from；缺失时拒绝，交人工复核。"""
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                raise OrchestratorError("运行不存在")
            if run.status != RunStatus.PAUSED.value:
                raise OrchestratorError(f"运行未暂停（当前 {run.status}）")
            origin = run.paused_from
            if not origin:
                raise OrchestratorError("缺少 paused_from，无法恢复；请人工复核")
            run.status = origin
            run.paused_from = ""
            run.updated_at = utcnow()
            session.commit()
        self.events.emit(
            "run.resumed",
            project_id=self._project_of(run_id),
            run_id=run_id,
            payload={"to": origin},
        )
        return {"run_id": run_id, "status": origin}

    def _transition(self, run_id: str, target: RunStatus, stage: Stage | None, reason: str = "") -> None:
        with self.session_factory() as session:
            run = session.get(Run, run_id)
            if run is None:
                return
            current = run.status
            if current == RunStatus.PAUSED.value:
                allowed = RUN_TRANSITIONS.get(run.paused_from or "", set())
            else:
                allowed = RUN_TRANSITIONS.get(current, set())
            if target.value not in allowed and current != target.value:
                raise OrchestratorError(f"非法 Run 状态迁移：{current} -> {target.value}")
            run.status = target.value
            run.paused_from = ""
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
