"""平台装配：把配置、存储、运行时、编排器组装成一份可直接使用的对象集合。"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable

from arp_lite.benchmarks.registry import build_default_registry
from arp_lite.core.contracts import ExperimentResult
from arp_lite.orchestration.approval import ApprovalService
from arp_lite.orchestration.module_registry import build_module_registry
from arp_lite.orchestration.orchestrator import ResearchOrchestrator
from arp_lite.orchestration.revision_router import RevisionRouter
from arp_lite.runtime.model_gateway import ModelGateway
from arp_lite.runtime.module_runner import build_runner
from arp_lite.runtime.tool_registry import ToolRegistry, build_default_tools
from arp_lite.storage.artifact_store import ArtifactStore
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore


def build_platform(
    config: dict[str, Any],
    *,
    use_mock: Iterable[str] = (),
    approval_mode: str | None = None,
) -> dict[str, Any]:
    paths = config["paths"]
    state = StateStore(paths["state_dir"])
    events = EventStore(paths["state_dir"], paths["log_dir"])
    artifacts = ArtifactStore(paths["artifact_dir"])
    models = ModelGateway(config.get("models", {}))
    benchmarks = build_default_registry()

    tools: ToolRegistry = build_default_tools(artifacts, benchmarks)

    async def run_benchmark(
        benchmark_id: str,
        algorithm_id: str,
        project_id: str,
        config: dict[str, Any] | None = None,
        seeds: list[int] | None = None,
        module_id: str = "RESEARCH",
    ) -> dict[str, Any]:
        result: ExperimentResult = await benchmarks.run(
            benchmark_id,
            algorithm_id,
            config or {},
            seeds or [0, 1, 2],
            project_id=project_id,
            artifact_store=artifacts,
            module_id=module_id,
        )
        return result.model_dump()

    tools.register(
        run_benchmark,
        name="run_benchmark",
        description="运行已注册的 Benchmark 与算法，返回 ExperimentResult",
        allowed_modules=["RESEARCH"],
        read_only=False,
        timeout_seconds=600,
    )

    order = list(config.get("modules", {}).get("order", ["IDEA", "RESEARCH", "WRITING", "REVIEW"]))
    registry = build_module_registry(order, mock_ids=use_mock)
    runner = build_runner(
        registry=registry,
        state=state,
        events=events,
        artifacts=artifacts,
        models=models,
        tools=tools,
        config=config,
    )

    revision_cfg = config.get("revision", {})
    rules_path = Path(
        revision_cfg.get("rules_file", "configs/revision_rules.yaml")
    )
    if not rules_path.is_absolute():
        rules_path = Path(config["repo_root"]) / rules_path
    router = RevisionRouter(
        state,
        events,
        rules_path=rules_path,
        max_rounds=int(revision_cfg.get("max_rounds", 2)),
        max_task_attempts=int(revision_cfg.get("max_task_attempts", 2)),
    )
    mode = approval_mode or config.get("runtime", {}).get("approval_mode", "manual")
    approvals = ApprovalService(state, events, mode=mode)
    orchestrator = ResearchOrchestrator(
        config=config,
        registry=registry,
        runner=runner,
        state=state,
        router=router,
        approvals=approvals,
    )
    return {
        "config": config,
        "state": state,
        "events": events,
        "artifacts": artifacts,
        "models": models,
        "tools": tools,
        "benchmarks": benchmarks,
        "registry": registry,
        "runner": runner,
        "router": router,
        "approvals": approvals,
        "orchestrator": orchestrator,
    }
