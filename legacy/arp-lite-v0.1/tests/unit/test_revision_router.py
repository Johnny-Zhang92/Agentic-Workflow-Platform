from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from arp_lite.core.contracts import (
    Finding,
    ModuleResult,
    ModuleStatus,
    ReviewDecision,
    RevisionTask,
)
from arp_lite.core.exceptions import ContractViolation, RevisionLimitReached
from arp_lite.orchestration.revision_router import RevisionRouter
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore

RULES = Path(__file__).resolve().parents[2] / "configs" / "revision_rules.yaml"


@pytest.fixture()
def router(tmp_path: Path) -> RevisionRouter:
    state = StateStore(tmp_path / "state")
    events = EventStore(tmp_path / "state", tmp_path / "logs")
    state.create_project("p1")
    return RevisionRouter(state, events, rules_path=RULES, max_rounds=2)


def test_legal_route(router: RevisionRouter) -> None:
    task = RevisionTask(
        target_module="RESEARCH",
        issue_category="missing_baseline",
        description="缺少 baseline",
        required_action="补充 baseline",
        acceptance_criteria=["有 baseline"],
        source_run_id="run",
    )
    assert router.route(task) == "RESEARCH"


def test_illegal_target_rejected(router: RevisionRouter) -> None:
    task = RevisionTask(
        target_module="WRITING",
        issue_category="missing_baseline",
        description="x",
        required_action="y",
        acceptance_criteria=["z"],
        source_run_id="run",
    )
    with pytest.raises(ContractViolation):
        router.route(task)


def test_unknown_category_without_default_rejected(router: RevisionRouter) -> None:
    task = RevisionTask(
        target_module="IDEA",
        issue_category="something_new",
        description="x",
        required_action="y",
        acceptance_criteria=["z"],
        source_run_id="run",
    )
    with pytest.raises(ContractViolation):
        router.route(task)


def test_human_decision_cannot_be_a_module_target() -> None:
    """HUMAN_DECISION 是项目状态，不是模块；RevisionTask 必须拒绝它。"""
    with pytest.raises(ValidationError):
        RevisionTask(
            target_module="HUMAN_DECISION",
            issue_category="project_scope",
            description="x",
            required_action="y",
            acceptance_criteria=["z"],
            source_run_id="run",
        )


def test_create_tasks_from_findings(router: RevisionRouter) -> None:
    result = ModuleResult(
        request_id="req",
        project_id="p1",
        run_id="run_1",
        module_id="REVIEW",
        status=ModuleStatus.NEEDS_REVISION,
        review_decision=ReviewDecision.MAJOR_REVISION,
        findings=[
            Finding(
                category="method_error",
                severity="major",
                description="方法有误",
                requires_action=True,
                confidence=0.8,
            )
        ],
        revision_tasks=[
            RevisionTask(
                target_module="RESEARCH",
                issue_category="method_error",
                description="方法有误",
                required_action="修正方法",
                acceptance_criteria=["方法可复现"],
                source_run_id="run_1",
            )
        ],
    )
    tasks = router.create_tasks(result, revision_round=1)
    assert len(tasks) == 1
    stored = router.state.list_tasks("p1")
    assert stored[0]["status"] == "PENDING"
    assert stored[0]["revision_round"] == 1
    types = [e["event_type"] for e in router.events.read_events("p1")]
    assert "REVISION_CREATED" in types


def test_round_limit(router: RevisionRouter) -> None:
    assert router.ensure_round_available({"revision_round": 1}) == 2
    with pytest.raises(RevisionLimitReached):
        router.ensure_round_available({"revision_round": 2})
