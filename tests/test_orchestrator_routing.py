from __future__ import annotations

from types import SimpleNamespace

from core.contracts import PluginResult, PluginStatus
from core.orchestrator import ResearchOrchestrator


def _orchestrator() -> ResearchOrchestrator:
    orch = object.__new__(ResearchOrchestrator)
    orch.settings = SimpleNamespace(max_revisions=2, gate_timeout_seconds=1)
    orch._cancel_events = {}
    orch.transitions = []
    orch._transition = lambda run, target, stage, reason="": orch.transitions.append(target.value)
    orch._phase_idea = lambda ctx, run: True
    orch._phase_research = lambda ctx, run: True
    orch._phase_write_review = lambda ctx, run: None
    orch._threads = {}
    return orch


def _reject(route: str) -> PluginResult:
    return PluginResult(
        request_id="req",
        project_id="proj",
        run_id="run",
        action_id="act",
        plugin_id="arp.review",
        status=PluginStatus.COMPLETED,
        metrics={"decision": "REJECT", "reject_route": route},
    )


def test_reject_routes_back_to_research() -> None:
    orch = _orchestrator()
    ctx = SimpleNamespace(reject_count=0)
    orch._route_reject(ctx, "run", _reject("RESEARCH"))
    assert orch.transitions == ["RESEARCH_RUNNING"]
    assert ctx.reject_count == 1


def test_reject_routes_to_idea() -> None:
    orch = _orchestrator()
    ctx = SimpleNamespace(reject_count=0)
    orch._route_reject(ctx, "run", _reject("IDEA"))
    assert orch.transitions == ["IDEA_RUNNING"]


def test_reject_terminal() -> None:
    orch = _orchestrator()
    ctx = SimpleNamespace(reject_count=0)
    orch._route_reject(ctx, "run", _reject("TERMINAL"))
    assert orch.transitions == ["REJECTED_TERMINAL"]


def test_second_reject_goes_to_human_review() -> None:
    orch = _orchestrator()
    ctx = SimpleNamespace(reject_count=1)
    orch._route_reject(ctx, "run", _reject("IDEA"))
    assert orch.transitions == ["HUMAN_REVIEW_REQUIRED"]


def test_final_approve_without_worker_completes() -> None:
    orch = _orchestrator()
    orch._continue_after_gate("run", "FINAL", "approve")
    assert orch.transitions == ["COMPLETED"]


def test_final_reject_without_worker_goes_to_human_review() -> None:
    orch = _orchestrator()
    orch._continue_after_gate("run", "FINAL", "reject")
    assert orch.transitions == ["HUMAN_REVIEW_REQUIRED"]


def test_idea_approve_without_worker_starts_research() -> None:
    orch = _orchestrator()
    called: list[str] = []
    orch._safe_execute_from = lambda run_id, stage: called.append(stage)
    orch._continue_after_gate("run", "IDEA", "approve")
    orch._threads["run"].join(2)
    assert called == ["RESEARCH"]


def test_research_reject_without_worker_goes_to_human_review() -> None:
    orch = _orchestrator()
    orch._continue_after_gate("run", "RESEARCH", "reject")
    assert orch.transitions == ["HUMAN_REVIEW_REQUIRED"]
