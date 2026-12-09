from __future__ import annotations

import pytest

from arp_lite.core.contracts import ReviewDecision
from arp_lite.mock_modules import MockReviewModule
from arp_lite.platform import build_platform

ALL_MOCK = ["IDEA", "RESEARCH", "WRITING", "REVIEW"]


async def test_pipeline_closed_loop_with_revision(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    report = await platform["orchestrator"].run_pipeline("proj_demo")

    assert report.status == "completed"
    assert report.revision_rounds == 1
    modules = [stage["module_id"] for stage in report.stages]
    assert modules.count("RESEARCH") >= 2, "Revision 必须触发 RESEARCH 真实重新执行"
    assert "REVISION_ROUTED" in [e["event_type"] for e in platform["events"].read_events("proj_demo")]

    project = platform["state"].load_project("proj_demo")
    assert project["status"] == "COMPLETED"
    assert set(project["completed_modules"]) == set(ALL_MOCK)
    assert len(project["stage_artifacts"]["REVIEW"]) == 1
    assert len(project["stage_artifacts"]["WRITING"]) >= 1

    runs = platform["state"].list_runs("proj_demo")
    assert len(runs) >= 6  # 4 首次 + RESEARCH/WRITING/REVIEW 至少各一次重跑
    assert all(run["status"] in {"COMPLETED", "NEEDS_REVISION"} for run in runs)


async def test_pipeline_resume_is_noop(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    await platform["orchestrator"].run_pipeline("proj_resume")
    runs_before = len(platform["state"].list_runs("proj_resume"))

    report = await platform["orchestrator"].run_pipeline("proj_resume")
    assert report.status == "completed"
    assert len(platform["state"].list_runs("proj_resume")) == runs_before


async def test_pipeline_stops_at_revision_limit(config, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        MockReviewModule,
        "_decide",
        staticmethod(lambda request: ReviewDecision.MAJOR_REVISION),
    )
    config["revision"]["max_rounds"] = 1
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="auto")
    report = await platform["orchestrator"].run_pipeline("proj_limit")
    assert report.status == "human_decision"
    assert platform["state"].load_project("proj_limit")["status"] == "HUMAN_DECISION"


async def test_manual_approval_pauses_pipeline(config) -> None:
    platform = build_platform(config, use_mock=ALL_MOCK, approval_mode="manual")
    report = await platform["orchestrator"].run_pipeline("proj_manual")
    assert report.status == "waiting_approval"
    assert report.pending_stage == "IDEA"
    types = [e["event_type"] for e in platform["events"].read_events("proj_manual")]
    assert "APPROVAL_REQUIRED" in types
