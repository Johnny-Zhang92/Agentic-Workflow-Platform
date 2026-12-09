"""ModuleRunner：平台调用学生模块的唯一入口。

统一负责：Run 记录、状态迁移、超时、异常捕获、有限重试、结果校验、事件与日志。
学生模块不能绕过 ModuleRunner 被平台直接调用。
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any

from arp_lite.core.context import RuntimeContext
from arp_lite.core.contracts import (
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
)
from arp_lite.core.events import utc_now
from arp_lite.core.exceptions import ContractViolation, ModuleNotRegistered
from arp_lite.core.module import ResearchModule
from arp_lite.orchestration.module_registry import ModuleRegistry
from arp_lite.storage.artifact_store import ArtifactStore
from arp_lite.storage.event_store import EventStore, ProjectEventSink
from arp_lite.storage.state_store import StateStore


class ModuleRunner:
    def __init__(
        self,
        *,
        registry: ModuleRegistry,
        state: StateStore,
        events: EventStore,
        artifacts: ArtifactStore,
        models: Any,
        tools: Any,
        config: dict[str, Any],
        max_retries: int = 1,
    ) -> None:
        self.registry = registry
        self.state = state
        self.events = events
        self.artifacts = artifacts
        self.models = models
        self.tools = tools
        self.config = config
        self.max_retries = max(0, max_retries)

    def _context(self, request: ModuleRequest) -> RuntimeContext:
        return RuntimeContext(
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            artifacts=self.artifacts,
            events=ProjectEventSink(
                self.events,
                project_id=request.project_id,
                run_id=request.run_id,
                module_id=request.module_id,
            ),
            models=self.models,
            tools=self.tools,
            config=self.config,
            revision_round=request.revision_round,
            parameters=request.parameters,
        )

    async def run(self, request: ModuleRequest) -> ModuleResult:
        module = self.registry.get(request.module_id)
        run_record: dict[str, Any] = {
            "run_id": request.run_id,
            "request_id": request.request_id,
            "project_id": request.project_id,
            "module_id": request.module_id,
            "status": "PENDING",
            "revision_round": request.revision_round,
            "parent_run_id": request.parent_run_id,
            "timeout_seconds": request.timeout_seconds,
            "attempts": 0,
            "created_at": utc_now(),
            "updated_at": utc_now(),
        }
        self.state.save_run(request.project_id, run_record)
        self.state.update_run(request.project_id, request.run_id, status="RUNNING")
        self.events.emit(
            "MODULE_STARTED",
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            payload={"revision_round": request.revision_round},
        )

        context = self._context(request)
        started = time.monotonic()
        attempts = 0
        last_error: tuple[str, str] | None = None

        for attempt in range(1, self.max_retries + 2):
            attempts = attempt
            self.state.update_run(request.project_id, request.run_id, attempts=attempt)
            try:
                result = await asyncio.wait_for(
                    module.run(request, context), timeout=request.timeout_seconds
                )
                self._validate_result(result, request)
                duration_ms = int((time.monotonic() - started) * 1000)
                self.state.update_run(
                    request.project_id,
                    request.run_id,
                    status=result.status.value.upper(),
                    duration_ms=duration_ms,
                    error_code=result.error_code,
                    error_message=result.error_message,
                )
                self.events.log(
                    project_id=request.project_id,
                    run_id=request.run_id,
                    module_id=request.module_id,
                    event_type="MODULE_COMPLETED",
                    message=f"{request.module_id} finished with {result.status.value}",
                    duration_ms=duration_ms,
                    status=result.status.value,
                    retry_count=attempt - 1,
                    artifact_count=len(result.output_artifacts),
                )
                self.events.emit(
                    "MODULE_COMPLETED",
                    project_id=request.project_id,
                    run_id=request.run_id,
                    module_id=request.module_id,
                    payload={
                        "status": result.status.value,
                        "review_decision": (
                            result.review_decision.value if result.review_decision else None
                        ),
                        "artifacts": [a.artifact_id for a in result.output_artifacts],
                        "duration_ms": duration_ms,
                        "attempts": attempt,
                    },
                )
                return result

            except ContractViolation:
                raise
            except TimeoutError:
                last_error = ("timeout", f"模块 {request.module_id} 超时（{request.timeout_seconds}s）")
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - 学生代码可能抛任意异常
                last_error = ("exception", f"{type(exc).__name__}: {exc}")

            self.events.log(
                project_id=request.project_id,
                run_id=request.run_id,
                module_id=request.module_id,
                event_type="MODULE_PROGRESS",
                message=f"attempt {attempt} failed: {last_error[1]}",
                level="ERROR",
                duration_ms=int((time.monotonic() - started) * 1000),
            )

        code, message = last_error or ("unknown", "未知失败")
        duration_ms = int((time.monotonic() - started) * 1000)
        self.state.update_run(
            request.project_id,
            request.run_id,
            status="FAILED",
            duration_ms=duration_ms,
            error_code=code,
            error_message=message,
        )
        self.events.emit(
            "MODULE_FAILED",
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            payload={"error_code": code, "error_message": message, "attempts": attempts},
        )
        self.events.log(
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            event_type="MODULE_FAILED",
            message=message,
            level="ERROR",
            duration_ms=duration_ms,
        )
        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            status=ModuleStatus.FAILED,
            error_code=code,
            error_message=message,
            metrics={"duration_ms": duration_ms, "attempts": attempts},
        )

    @staticmethod
    def _validate_result(result: Any, request: ModuleRequest) -> None:
        if not isinstance(result, ModuleResult):
            raise ContractViolation(
                f"模块 {request.module_id} 返回了 {type(result).__name__}，必须返回 ModuleResult"
            )
        if result.run_id != request.run_id:
            raise ContractViolation(
                f"run_id 不一致：请求 {request.run_id}，返回 {result.run_id}"
            )
        if result.module_id != request.module_id:
            raise ContractViolation(
                f"module_id 不一致：请求 {request.module_id}，返回 {result.module_id}"
            )
        if result.project_id != request.project_id:
            raise ContractViolation("project_id 不一致")
        for ref in result.output_artifacts:
            if ref.project_id != request.project_id:
                raise ContractViolation(
                    f"Artifact {ref.artifact_id} 的 project_id 与本次运行不一致"
                )


def build_runner(
    *,
    registry: ModuleRegistry,
    state: StateStore,
    events: EventStore,
    artifacts: ArtifactStore,
    models: Any,
    tools: Any,
    config: dict[str, Any],
) -> ModuleRunner:
    return ModuleRunner(
        registry=registry,
        state=state,
        events=events,
        artifacts=artifacts,
        models=models,
        tools=tools,
        config=config,
        max_retries=int(config.get("runtime", {}).get("max_module_retries", 1)),
    )


def module_artifact_dir(config: dict[str, Any]) -> Path:
    return Path(config["paths"]["artifact_dir"])
