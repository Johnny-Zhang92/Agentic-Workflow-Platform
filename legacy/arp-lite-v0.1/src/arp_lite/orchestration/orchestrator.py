"""平台级编排：按科研阶段调用四个模块，处理人工确认与 Revision 闭环。

关键约束：
- 阶段迁移由 Python 规则控制，不交给 Manager Agent 自由决定；
- 模块只能通过 ModuleRunner 执行；
- Revision 必须产生新的模块执行和新 Artifact 版本，而不是只生成一段新文字。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

from arp_lite.core.contracts import (
    MODULE_IDS,
    ArtifactRef,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
    ProjectStatus,
    ReviewDecision,
)
from arp_lite.core.exceptions import (
    ApprovalRequired,
    ArpError,
    RevisionLimitReached,
)
from arp_lite.orchestration.approval import ApprovalService
from arp_lite.orchestration.module_registry import ModuleRegistry
from arp_lite.orchestration.revision_router import RevisionRouter
from arp_lite.orchestration.state_machine import StateMachine, status_after
from arp_lite.runtime.module_runner import ModuleRunner
from arp_lite.storage.state_store import StateStore


@dataclass
class PipelineReport:
    project_id: str
    status: str
    stages: list[dict[str, Any]] = field(default_factory=list)
    revision_rounds: int = 0
    artifacts: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    pending_stage: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "status": self.status,
            "revision_rounds": self.revision_rounds,
            "artifacts": self.artifacts,
            "warnings": self.warnings,
            "pending_stage": self.pending_stage,
            "stages": self.stages,
        }


class ResearchOrchestrator:
    def __init__(
        self,
        *,
        config: dict[str, Any],
        registry: ModuleRegistry,
        runner: ModuleRunner,
        state: StateStore,
        router: RevisionRouter,
        approvals: ApprovalService,
    ) -> None:
        self.config = config
        self.registry = registry
        self.runner = runner
        self.state = state
        self.router = router
        self.approvals = approvals
        self.machine = StateMachine(state, runner.events)
        self.events = runner.events

    # ------------------------------------------------------------ 单模块执行
    async def run_module(
        self,
        module_id: str,
        project_id: str,
        *,
        input_artifacts: Sequence[ArtifactRef] = (),
        task_description: str = "",
        revision_round: int = 0,
        parameters: dict[str, Any] | None = None,
        parent_run_id: str | None = None,
    ) -> ModuleResult:
        project = self.state.load_project(project_id)
        target_status = status_after(module_id, running=True)
        if project["status"] != target_status.value:
            self.machine.transition_project(
                project, target_status, reason=f"start {module_id}"
            )
        request = ModuleRequest(
            project_id=project_id,
            module_id=module_id,
            task_description=task_description or f"{module_id} stage",
            input_artifacts=list(input_artifacts),
            parameters=parameters or {},
            revision_round=revision_round,
            parent_run_id=parent_run_id,
            timeout_seconds=int(
                self.config.get("runtime", {}).get("default_timeout_seconds", 900)
            ),
        )
        result = await self.runner.run(request)

        project = self.state.load_project(project_id)
        project["current_module"] = module_id
        project["last_run_id"] = result.run_id
        project.setdefault("stage_artifacts", {})[module_id] = [
            ref.model_dump() for ref in result.output_artifacts
        ]
        if result.status is ModuleStatus.COMPLETED and module_id not in project["completed_modules"]:
            project["completed_modules"].append(module_id)
        self.state.save_project(project)
        return result

    # ------------------------------------------------------------- Pipeline
    async def run_pipeline(
        self,
        project_id: str,
        *,
        modules: Iterable[str] | None = None,
        resume: bool = True,
        templates: dict[str, str] | None = None,
    ) -> PipelineReport:
        if not self.state.project_exists(project_id):
            self.state.create_project(project_id, name=project_id)
            self.events.emit("PROJECT_CREATED", project_id=project_id)
        module_list = list(modules or self.config.get("modules", {}).get("order", MODULE_IDS))
        unknown = [m for m in module_list if m not in MODULE_IDS]
        if unknown:
            raise ArpError(f"非法模块序列：{unknown}")
        with self.state.locked(project_id):
            try:
                return await self._run(project_id, module_list, resume, templates or {})
            except _Halt as halt:
                return halt.report

    async def _run(
        self,
        project_id: str,
        modules: list[str],
        resume: bool,
        templates: dict[str, str],
    ) -> PipelineReport:
        project = self.state.load_project(project_id)
        report = PipelineReport(project_id=project_id, status="running")
        if resume and project["status"] == ProjectStatus.COMPLETED.value:
            report.status = "completed"
            report.revision_rounds = int(project.get("revision_round", 0))
            report.artifacts = self._flat(self._load_artifacts(project, modules))
            project.setdefault("history", []).append(
                {"from": "COMPLETED", "to": "COMPLETED", "reason": "resume: no-op", "run_id": None}
            )
            return report
        artifacts = self._load_artifacts(project, modules)
        completed = set(project.get("completed_modules", [])) if resume else set()
        if not resume:
            artifacts.clear()
            project["completed_modules"] = []
            project["revision_round"] = 0
            self.state.save_project(project)

        revision_round = int(project.get("revision_round", 0))
        max_rounds = self.router.max_rounds
        reviews_done = 0

        def inputs_for(module_id: str) -> list[ArtifactRef]:
            index = modules.index(module_id)
            if index == 0:
                return []
            return list(artifacts.get(modules[index - 1], []))

        async def execute(
            module_id: str, parameters: dict[str, Any] | None = None
        ) -> ModuleResult:
            nonlocal report
            if resume and module_id in completed and artifacts.get(module_id):
                report.stages.append(
                    {
                        "module_id": module_id,
                        "status": "reused",
                        "artifacts": [a.artifact_id for a in artifacts[module_id]],
                    }
                )
                return ModuleResult(
                    request_id="reused",
                    project_id=project_id,
                    run_id="reused",
                    module_id=module_id,
                    status=ModuleStatus.COMPLETED,
                    output_artifacts=list(artifacts[module_id]),
                )
            if module_id == "RESEARCH":
                self._require_approval(project_id, "IDEA", report)
            if module_id == "WRITING":
                self._require_approval(project_id, "RESEARCH", report)
            result = await self.run_module(
                module_id,
                project_id,
                input_artifacts=inputs_for(module_id),
                task_description=templates.get(module_id, f"{module_id} stage"),
                revision_round=revision_round,
                parameters=parameters or {},
            )
            report.stages.append(
                {
                    "module_id": module_id,
                    "run_id": result.run_id,
                    "status": result.status.value,
                    "review_decision": (
                        result.review_decision.value if result.review_decision else None
                    ),
                    "artifacts": [a.artifact_id for a in result.output_artifacts],
                    "duration_ms": result.metrics.get("duration_ms"),
                }
            )
            if result.status is ModuleStatus.COMPLETED:
                artifacts[module_id] = list(result.output_artifacts)
            return result

        for module_id in modules:
            if module_id == "REVIEW":
                continue
            result = await execute(module_id)
            if result.status is ModuleStatus.FAILED:
                return self._fail(report, project, result)
            if result.status is ModuleStatus.BLOCKED:
                return self._human(report, project, "模块返回 blocked")
            if result.status is ModuleStatus.NEEDS_REVISION:
                return self._human(report, project, "非 REVIEW 模块返回 needs_revision")

        if "REVIEW" not in modules:
            project = self.state.load_project(project_id)
            if project["status"] != ProjectStatus.COMPLETED.value:
                self.machine.transition_project(project, ProjectStatus.COMPLETED, reason="pipeline done")
                self.events.emit("PROJECT_COMPLETED", project_id=project_id)
            report.status = "completed"
            report.artifacts = self._flat(artifacts)
            return report

        # ---------------------------------------------------------- REVIEW 循环
        pending_tasks: list[dict[str, Any]] = []
        while True:
            review = await execute(
                "REVIEW",
                parameters={"revision_tasks": pending_tasks} if pending_tasks else None,
            )
            reviews_done += 1
            if review.status is ModuleStatus.FAILED:
                return self._fail(report, project, review)
            if review.status is ModuleStatus.BLOCKED:
                return self._human(report, project, "REVIEW 返回 blocked")

            decision = review.review_decision
            if decision is ReviewDecision.ACCEPT:
                project = self.state.load_project(project_id)
                self.machine.transition_project(
                    project, ProjectStatus.COMPLETED, reason="review accept", run_id=review.run_id
                )
                self.events.emit(
                    "PROJECT_COMPLETED",
                    project_id=project_id,
                    run_id=review.run_id,
                    payload={"decision": "accept"},
                )
                report.status = "completed"
                report.revision_rounds = revision_round
                report.artifacts = self._flat(artifacts)
                return report

            if decision is ReviewDecision.REJECT:
                return self._human(report, project, "REVIEW 返回 reject，需要人工重新定位")

            if decision is None and review.status is ModuleStatus.COMPLETED:
                project = self.state.load_project(project_id)
                self.machine.transition_project(
                    project, ProjectStatus.COMPLETED, reason="review 无决定", run_id=review.run_id
                )
                report.status = "completed"
                report.revision_rounds = revision_round
                report.artifacts = self._flat(artifacts)
                return report

            # major / minor revision
            try:
                revision_round = self.router.ensure_round_available(
                    dict(project, revision_round=revision_round)
                )
            except RevisionLimitReached as exc:
                report.warnings.append(str(exc))
                return self._human(report, project, str(exc))
            if reviews_done > max_rounds + 1:
                report.warnings.append("审稿轮次超过上限")
                return self._human(report, project, "审稿轮次超过上限")

            tasks = self.router.create_tasks(review, revision_round=revision_round)
            target = tasks[0].target_module
            project = self.state.load_project(project_id)
            project["revision_round"] = revision_round
            self.state.save_project(project)
            self.machine.transition_project(
                project,
                ProjectStatus.REVISION_PENDING,
                reason=f"revision round {revision_round} -> {target}",
                run_id=review.run_id,
            )
            self.events.emit(
                "REVISION_ROUTED",
                project_id=project_id,
                run_id=review.run_id,
                payload={
                    "round": revision_round,
                    "target_module": target,
                    "task_ids": [t.task_id for t in tasks],
                },
            )

            target_index = modules.index(target)
            pending_tasks = [task.model_dump() for task in tasks]
            for follow in modules[target_index:]:
                if follow == "REVIEW":
                    continue
                completed.discard(follow)
                result = await execute(follow, parameters={"revision_tasks": pending_tasks})
                if result.status is ModuleStatus.FAILED:
                    return self._fail(report, project, result)
                if result.status is ModuleStatus.BLOCKED:
                    return self._human(report, project, f"{follow} 返回 blocked")

            # 目标模块与其下游都已重跑成功，修改任务才算完成
            for task in tasks:
                for record in self.state.list_tasks(project_id):
                    if record.get("task_id") == task.task_id:
                        record["status"] = "COMPLETED"
                        self.state.save_task(project_id, record)
            self.events.emit(
                "REVISION_COMPLETED",
                project_id=project_id,
                run_id=review.run_id,
                payload={
                    "round": revision_round,
                    "target_module": target,
                    "task_ids": [t.task_id for t in tasks],
                },
            )
            report.revision_rounds = revision_round

    # ------------------------------------------------------------- 辅助
    def _require_approval(self, project_id: str, stage: str, report: PipelineReport) -> None:
        try:
            self.approvals.require(project_id, stage)
        except ApprovalRequired as exc:
            project = self.state.load_project(project_id)
            waiting = ProjectStatus.WAITING_IDEA_APPROVAL if stage == "IDEA" else ProjectStatus.WAITING_RESEARCH_APPROVAL
            if project["status"] != waiting.value:
                self.machine.transition_project(project, waiting, reason=f"wait {stage} approval")
            report.status = "waiting_approval"
            report.pending_stage = stage
            raise _Halt(report) from exc

    def _fail(
        self, report: PipelineReport, project: dict[str, Any], result: ModuleResult
    ) -> PipelineReport:
        project = self.state.load_project(project["project_id"])
        if project["status"] not in {"FAILED", "COMPLETED", "CANCELLED"}:
            self.machine.transition_project(project, ProjectStatus.FAILED, reason=result.error_message or "module failed")
        self.events.emit(
            "PROJECT_FAILED",
            project_id=project["project_id"],
            run_id=result.run_id,
            payload={"error_code": result.error_code, "error_message": result.error_message},
        )
        report.status = "failed"
        report.warnings.append(result.error_message or "module failed")
        return report

    def _human(
        self, report: PipelineReport, project: dict[str, Any], reason: str
    ) -> PipelineReport:
        project = self.state.load_project(project["project_id"])
        if project["status"] not in {"HUMAN_DECISION", "COMPLETED", "CANCELLED"}:
            self.machine.transition_project(project, ProjectStatus.HUMAN_DECISION, reason=reason)
        report.status = "human_decision"
        report.warnings.append(reason)
        return report

    @staticmethod
    def _load_artifacts(
        project: dict[str, Any], modules: list[str]
    ) -> dict[str, list[ArtifactRef]]:
        raw = project.get("stage_artifacts", {})
        return {
            module_id: [ArtifactRef(**item) for item in raw.get(module_id, [])]
            for module_id in modules
            if raw.get(module_id)
        }

    @staticmethod
    def _flat(artifacts: dict[str, list[ArtifactRef]]) -> list[str]:
        ids: list[str] = []
        for refs in artifacts.values():
            ids.extend(ref.artifact_id for ref in refs)
        return ids


class _Halt(Exception):
    """内部信号：pipeline 在审批点暂停。"""

    def __init__(self, report: PipelineReport) -> None:
        super().__init__("halt")
        self.report = report
