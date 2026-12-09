from __future__ import annotations

import pytest
from pydantic import ValidationError

from arp_lite.core.contracts import (
    ArtifactRef,
    ModuleRequest,
    ModuleResult,
    ModuleStatus,
    ReviewDecision,
    RevisionTask,
)


def test_invalid_module_id_rejected() -> None:
    with pytest.raises(ValidationError):
        ModuleRequest(project_id="p", module_id="MANAGER", task_description="x")


def test_contract_version_mismatch_rejected() -> None:
    with pytest.raises(ValidationError):
        ModuleRequest(
            project_id="p",
            module_id="IDEA",
            task_description="x",
            contract_version="0.2",
        )


@pytest.mark.parametrize(
    "bad_path",
    ["/etc/passwd", "../secret.txt", "a/../../b.txt", "C:/Windows/win.ini"],
)
def test_artifact_ref_rejects_unsafe_paths(bad_path: str) -> None:
    with pytest.raises(ValidationError):
        ArtifactRef(
            artifact_id="art_1",
            project_id="p",
            artifact_type="MANUSCRIPT",
            filename="m.md",
            relative_path=bad_path,
            sha256="a" * 64,
            created_by_module="IDEA",
        )


def test_needs_revision_requires_tasks() -> None:
    with pytest.raises(ValidationError):
        ModuleResult(
            request_id="r",
            project_id="p",
            run_id="run",
            module_id="REVIEW",
            status=ModuleStatus.NEEDS_REVISION,
        )


def test_failed_requires_error() -> None:
    with pytest.raises(ValidationError):
        ModuleResult(
            request_id="r",
            project_id="p",
            run_id="run",
            module_id="IDEA",
            status=ModuleStatus.FAILED,
        )


def test_completed_with_error_rejected() -> None:
    with pytest.raises(ValidationError):
        ModuleResult(
            request_id="r",
            project_id="p",
            run_id="run",
            module_id="IDEA",
            status=ModuleStatus.COMPLETED,
            error_message="boom",
        )


def test_revision_task_target_must_be_known_module() -> None:
    with pytest.raises(ValidationError):
        RevisionTask(
            target_module="PLATFORM",
            issue_category="method_error",
            description="x",
            required_action="y",
            acceptance_criteria=["z"],
            source_run_id="run",
        )


def test_review_decision_and_status_are_independent() -> None:
    result = ModuleResult(
        request_id="r",
        project_id="p",
        run_id="run",
        module_id="REVIEW",
        status=ModuleStatus.NEEDS_REVISION,
        review_decision=ReviewDecision.MAJOR_REVISION,
        revision_tasks=[
            RevisionTask(
                target_module="RESEARCH",
                issue_category="missing_baseline",
                description="缺少 baseline",
                required_action="补充 baseline",
                acceptance_criteria=["有 baseline 结果"],
                source_run_id="run",
            )
        ],
    )
    assert result.status is ModuleStatus.NEEDS_REVISION
    assert result.review_decision is ReviewDecision.MAJOR_REVISION
