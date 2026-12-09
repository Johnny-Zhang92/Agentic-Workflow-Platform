from __future__ import annotations

import asyncio

import pytest

from arp_lite.core.contracts import (
    ModuleManifest,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
)
from arp_lite.core.exceptions import ContractViolation
from arp_lite.orchestration.module_registry import ModuleRegistry
from arp_lite.runtime.module_runner import build_runner


class FakeModule:
    manifest = ModuleManifest(
        module_id="IDEA",
        name="Fake",
        version="0.0.1",
        description="test double",
    )

    def __init__(self, behaviour: str = "ok", delay: float = 0.0) -> None:
        self.behaviour = behaviour
        self.delay = delay
        self.calls = 0

    async def run(self, request: ModuleRequest, context) -> ModuleResult:
        self.calls += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.behaviour == "raise":
            raise RuntimeError("学生代码炸了")
        if self.behaviour == "bad":
            return {"status": "completed"}  # type: ignore[return-value]
        if self.behaviour == "flaky" and self.calls == 1:
            raise RuntimeError("第一次失败")
        return ModuleResult(
            request_id=request.request_id,
            project_id=request.project_id,
            run_id=request.run_id,
            module_id=request.module_id,
            status=ModuleStatus.COMPLETED,
            summary="ok",
        )


def make_runner(platform, module: FakeModule, *, retries: int = 0):
    registry = ModuleRegistry([module])
    return build_runner(
        registry=registry,
        state=platform["state"],
        events=platform["events"],
        artifacts=platform["artifacts"],
        models=platform["models"],
        tools=platform["tools"],
        config={**platform["config"], "runtime": {"max_module_retries": retries}},
    )


def make_request(project_id: str = "p1", *, timeout: int = 5) -> ModuleRequest:
    return ModuleRequest(
        project_id=project_id,
        module_id="IDEA",
        task_description="test",
        timeout_seconds=timeout,
    )


async def test_runner_records_success(platform) -> None:
    platform["state"].create_project("p1")
    runner = make_runner(platform, FakeModule())
    result = await runner.run(make_request())
    assert result.status is ModuleStatus.COMPLETED
    run = platform["state"].load_run("p1", result.run_id)
    assert run["status"] == "COMPLETED"
    types = [e["event_type"] for e in platform["events"].read_events("p1")]
    assert "MODULE_STARTED" in types and "MODULE_COMPLETED" in types


async def test_runner_timeout_marks_failed(platform) -> None:
    platform["state"].create_project("p1")
    runner = make_runner(platform, FakeModule(delay=2.0))
    result = await runner.run(make_request(timeout=1))
    assert result.status is ModuleStatus.FAILED
    assert result.error_code == "timeout"
    assert platform["state"].load_run("p1", result.run_id)["status"] == "FAILED"


async def test_runner_exception_marks_failed(platform) -> None:
    platform["state"].create_project("p1")
    runner = make_runner(platform, FakeModule(behaviour="raise"))
    result = await runner.run(make_request())
    assert result.status is ModuleStatus.FAILED
    assert "RuntimeError" in (result.error_message or "")


async def test_runner_rejects_non_module_result(platform) -> None:
    platform["state"].create_project("p1")
    runner = make_runner(platform, FakeModule(behaviour="bad"))
    with pytest.raises(ContractViolation):
        await runner.run(make_request())


async def test_runner_retries_transient_failure(platform) -> None:
    platform["state"].create_project("p1")
    module = FakeModule(behaviour="flaky")
    runner = make_runner(platform, module, retries=1)
    result = await runner.run(make_request())
    assert result.status is ModuleStatus.COMPLETED
    assert module.calls == 2
    assert platform["state"].load_run("p1", result.run_id)["attempts"] == 2
