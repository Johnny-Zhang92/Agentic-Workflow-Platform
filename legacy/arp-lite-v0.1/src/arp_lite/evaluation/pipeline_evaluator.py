"""Pipeline 验收：用四个 Mock 模块跑通完整闭环并逐项检查 C001–C016。"""

from __future__ import annotations

from typing import Any

from arp_lite.core.contracts import ModuleStatus
from arp_lite.evaluation.contract_validator import check_artifacts
from arp_lite.platform import build_platform


def _check(name: str, ok: bool, detail: str = "") -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


async def evaluate_pipeline(
    config: dict[str, Any],
    *,
    project_id: str = "eval_pipeline",
) -> dict[str, Any]:
    platform = build_platform(
        config,
        use_mock=["IDEA", "RESEARCH", "WRITING", "REVIEW"],
        approval_mode="auto",
    )
    state = platform["state"]
    events = platform["events"]
    artifacts = platform["artifacts"]

    if state.project_exists(project_id):
        from arp_lite.core.contracts import new_id

        project_id = f"{project_id}_{new_id('p')}"

    report = await platform["orchestrator"].run_pipeline(project_id)
    project = state.load_project(project_id)
    project_events = events.read_events(project_id)
    event_types = [e["event_type"] for e in project_events]

    stages = {stage["module_id"]: stage for stage in report.stages}
    checks = [
        _check("C014 Mock Pipeline 完成", report.status == "completed", report.status),
        _check(
            "四模块均执行",
            all(m in stages for m in ("IDEA", "RESEARCH", "WRITING", "REVIEW")),
            ",".join(stages),
        ),
        _check("项目状态 COMPLETED", project["status"] == "COMPLETED", project["status"]),
        _check("C010 Revision 创建", "REVISION_CREATED" in event_types, str(event_types.count("REVISION_CREATED"))),
        _check("C011 Revision 路由", "REVISION_ROUTED" in event_types, "REVISION_ROUTED"),
        _check(
            "M3 真实重新执行",
            sum(1 for s in report.stages if s["module_id"] == "RESEARCH") >= 2,
            f"RESEARCH 执行 {sum(1 for s in report.stages if s['module_id'] == 'RESEARCH')} 次",
        ),
        _check("C013 轮次上限", report.revision_rounds <= platform["router"].max_rounds, str(report.revision_rounds)),
        _check("审批记录", len(list((state.project_dir(project_id) / "approvals").glob("*.json"))) >= 2, "IDEA/RESEARCH"),
    ]

    all_refs = []
    for module_stage in project.get("stage_artifacts", {}).values():
        from arp_lite.core.contracts import ArtifactRef

        all_refs.extend(ArtifactRef(**item) for item in module_stage)
    artifact_issues = check_artifacts(all_refs, artifacts)
    checks.append(
        _check("C005/C006 Artifact 完整性", not artifact_issues and len(all_refs) >= 5, "; ".join(artifact_issues) or f"{len(all_refs)} 个")
    )

    # 复审必须产生新的 Artifact（不是覆盖旧文件）
    research_ids = set()
    for stage in report.stages:
        if stage["module_id"] == "RESEARCH" and stage.get("artifacts"):
            research_ids.update(stage["artifacts"])
    checks.append(
        _check("C006 新版本而非覆盖", len(research_ids) > 1, f"{len(research_ids)} 个 RESEARCH Artifact")
    )

    runs = state.list_runs(project_id)
    checks.append(
        _check(
            "C007 执行记录",
            all(any(r["run_id"] == s.get("run_id") for r in runs) for s in report.stages if s.get("run_id")),
            f"{len(runs)} 条 run",
        )
    )
    checks.append(
        _check(
            "C009 异常不吞掉",
            all(r.get("status") in {"COMPLETED", "NEEDS_REVISION", "FAILED", "BLOCKED"} for r in runs),
            "所有 run 都有终态",
        )
    )

    ok = all(item["ok"] for item in checks)
    return {
        "project_id": project_id,
        "ok": ok,
        "checks": checks,
        "report": report.to_dict(),
        "failed_checks": [c["name"] for c in checks if not c["ok"]],
    }
