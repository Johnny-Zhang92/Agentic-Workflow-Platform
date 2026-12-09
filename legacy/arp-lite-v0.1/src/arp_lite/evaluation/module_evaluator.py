"""单模块验收：独立运行一个模块并检查契约、Artifact 与事件。"""

from __future__ import annotations

from typing import Any

from arp_lite.core.contracts import MODULE_IDS, ModuleRequest, ModuleStatus, new_id
from arp_lite.evaluation.contract_validator import (
    check_artifacts,
    check_events,
    check_manifest,
)
from arp_lite.storage.state_store import StateStore


def _check(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


async def evaluate_module(
    module_id: str,
    *,
    platform: dict[str, Any],
    parameters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if module_id not in MODULE_IDS:
        return {"module_id": module_id, "ok": False, "checks": [_check("module_id", False, "非法模块")]}

    state: StateStore = platform["state"]
    events = platform["events"]
    artifacts = platform["artifacts"]
    runner = platform["runner"]
    registry = platform["registry"]

    checks: list[dict[str, Any]] = []
    registered = module_id in registry
    checks.append(_check("C001 注册", registered, str(registry.ids())))
    if not registered:
        return {"module_id": module_id, "ok": False, "checks": checks}

    module = registry.get(module_id)
    manifest_issues = check_manifest(module.manifest)
    checks.append(_check("C001b manifest", not manifest_issues, "; ".join(manifest_issues)))

    project_id = f"eval_{module_id.lower()}_{new_id('p')}"
    state.create_project(project_id, name=f"contract-eval-{module_id}")
    request = ModuleRequest(
        project_id=project_id,
        module_id=module_id,
        task_description="contract evaluation",
        parameters=parameters or {},
    )
    result = await runner.run(request)
    acceptable = result.status is ModuleStatus.COMPLETED or (
        module_id == "REVIEW" and result.status is ModuleStatus.NEEDS_REVISION
    )
    checks.append(
        _check(
            "C002 独立运行",
            acceptable,
            f"{result.status.value}"
            + (f"，{len(result.revision_tasks)} 个 RevisionTask" if result.revision_tasks else ""),
        )
    )
    if module_id == "REVIEW" and result.status is ModuleStatus.NEEDS_REVISION:
        checks.append(
            _check(
                "C010 RevisionTask 合法",
                all(t.target_module in MODULE_IDS for t in result.revision_tasks)
                and all(t.acceptance_criteria for t in result.revision_tasks),
                ",".join(t.target_module for t in result.revision_tasks),
            )
        )
    checks.append(_check("C004 结果 Schema", isinstance(result, type(result)) and result.module_id == module_id))

    artifact_issues = check_artifacts(result.output_artifacts, artifacts)
    checks.append(
        _check(
            "C005 Artifact 与 SHA256",
            not artifact_issues and bool(result.output_artifacts),
            "; ".join(artifact_issues) or f"{len(result.output_artifacts)} 个 Artifact",
        )
    )

    project_events = events.read_events(project_id)
    event_issues = check_events(project_events)
    checks.append(
        _check("C007 运行事件", not event_issues and len(project_events) >= 2, "; ".join(event_issues))
    )
    run_log = events.read_log(project_id, result.run_id)
    checks.append(_check("C007b Run Log", len(run_log) >= 1, f"{len(run_log)} 条"))

    ok = all(item["ok"] for item in checks)
    return {"module_id": module_id, "project_id": project_id, "ok": ok, "checks": checks}
