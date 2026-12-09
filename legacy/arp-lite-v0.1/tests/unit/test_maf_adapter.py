from __future__ import annotations

import asyncio

import pytest

from arp_lite.runtime.maf_adapter import (
    InProcessWorkflow,
    Step,
    build_linear_workflow,
    run_workflow,
)


def test_inprocess_workflow_runs_steps_in_order() -> None:
    calls: list[str] = []

    def first(text: str) -> str:
        calls.append("first")
        return text.strip()

    async def second(text: str) -> str:
        calls.append("second")
        return text.upper()

    workflow = build_linear_workflow([Step("first", first), Step("second", second)])
    assert isinstance(workflow, InProcessWorkflow)
    assert asyncio.run(run_workflow(workflow, "  abc  ")) == "ABC"
    assert calls == ["first", "second"]


def test_empty_workflow_rejected() -> None:
    with pytest.raises(ValueError):
        build_linear_workflow([])
