from __future__ import annotations

from pathlib import Path

import pytest

from arp_lite.core.exceptions import StateTransitionError
from arp_lite.orchestration.state_machine import StateMachine
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore


@pytest.fixture()
def machine(tmp_path: Path) -> StateMachine:
    state = StateStore(tmp_path / "state")
    events = EventStore(tmp_path / "state", tmp_path / "logs")
    return StateMachine(state, events)


def test_project_happy_path(machine: StateMachine) -> None:
    project = machine.state.create_project("p1", name="demo")
    machine.transition_project(project, "IDEA_RUNNING")
    machine.transition_project(project, "WAITING_IDEA_APPROVAL")
    machine.transition_project(project, "RESEARCH_RUNNING")
    assert machine.state.load_project("p1")["status"] == "RESEARCH_RUNNING"
    assert len(machine.events.read_events("p1")) == 3


def test_illegal_transition_rejected(machine: StateMachine) -> None:
    project = machine.state.create_project("p1")
    machine.transition_project(project, "IDEA_RUNNING")
    with pytest.raises(StateTransitionError):
        machine.transition_project(project, "COMPLETED")


def test_completed_is_terminal(machine: StateMachine) -> None:
    project = machine.state.create_project("p1")
    machine.transition_project(project, "IDEA_RUNNING")
    machine.transition_project(project, "WAITING_IDEA_APPROVAL")
    machine.transition_project(project, "RESEARCH_RUNNING")
    machine.transition_project(project, "WRITING_RUNNING")
    machine.transition_project(project, "REVIEW_RUNNING")
    machine.transition_project(project, "COMPLETED")
    with pytest.raises(StateTransitionError):
        machine.transition_project(project, "IDEA_RUNNING")


def test_run_and_task_transitions(machine: StateMachine) -> None:
    assert machine.transition_run("PENDING", "RUNNING") == "RUNNING"
    assert machine.transition_run("RUNNING", "COMPLETED") == "COMPLETED"
    with pytest.raises(StateTransitionError):
        machine.transition_run("COMPLETED", "RUNNING")
    assert machine.transition_task("PENDING", "ASSIGNED") == "ASSIGNED"
    with pytest.raises(StateTransitionError):
        machine.transition_task("COMPLETED", "RUNNING")
