"""平台事件定义。事件是追加写的，不允许修改历史。"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

# 建议事件类型（V0.1 固定集合，新增需走接口变更）
PROJECT_CREATED = "PROJECT_CREATED"
MODULE_STARTED = "MODULE_STARTED"
MODULE_PROGRESS = "MODULE_PROGRESS"
MODULE_COMPLETED = "MODULE_COMPLETED"
MODULE_FAILED = "MODULE_FAILED"
AGENT_STARTED = "AGENT_STARTED"
AGENT_COMPLETED = "AGENT_COMPLETED"
TOOL_STARTED = "TOOL_STARTED"
TOOL_COMPLETED = "TOOL_COMPLETED"
ARTIFACT_CREATED = "ARTIFACT_CREATED"
APPROVAL_REQUIRED = "APPROVAL_REQUIRED"
APPROVAL_GRANTED = "APPROVAL_GRANTED"
APPROVAL_REJECTED = "APPROVAL_REJECTED"
REVISION_CREATED = "REVISION_CREATED"
REVISION_ROUTED = "REVISION_ROUTED"
REVISION_COMPLETED = "REVISION_COMPLETED"
CHECKPOINT_SAVED = "CHECKPOINT_SAVED"
PROJECT_COMPLETED = "PROJECT_COMPLETED"
PROJECT_FAILED = "PROJECT_FAILED"
PROJECT_RESUMED = "PROJECT_RESUMED"

EVENT_TYPES: frozenset[str] = frozenset(
    {
        PROJECT_CREATED,
        MODULE_STARTED,
        MODULE_PROGRESS,
        MODULE_COMPLETED,
        MODULE_FAILED,
        AGENT_STARTED,
        AGENT_COMPLETED,
        TOOL_STARTED,
        TOOL_COMPLETED,
        ARTIFACT_CREATED,
        APPROVAL_REQUIRED,
        APPROVAL_GRANTED,
        APPROVAL_REJECTED,
        REVISION_CREATED,
        REVISION_ROUTED,
        REVISION_COMPLETED,
        CHECKPOINT_SAVED,
        PROJECT_COMPLETED,
        PROJECT_FAILED,
        PROJECT_RESUMED,
    }
)

REQUIRED_EVENT_FIELDS: tuple[str, ...] = ("event_id", "timestamp", "event_type")


def utc_now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def make_event(
    event_type: str,
    *,
    project_id: str,
    run_id: str | None = None,
    module_id: str | None = None,
    agent_id: str | None = None,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"未定义的事件类型：{event_type}")
    return {
        "event_id": f"evt_{uuid.uuid4().hex[:8]}",
        "timestamp": utc_now(),
        "event_type": event_type,
        "project_id": project_id,
        "run_id": run_id,
        "module_id": module_id,
        "agent_id": agent_id,
        "payload": payload or {},
    }
