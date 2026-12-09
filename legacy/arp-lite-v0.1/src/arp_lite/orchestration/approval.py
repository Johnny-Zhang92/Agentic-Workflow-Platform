"""人工确认点：V0.1 用文件记录审批结果，auto 模式仅用于集成测试。"""

from __future__ import annotations

from typing import Any

from arp_lite.core.exceptions import ApprovalRequired, ArpError
from arp_lite.storage.event_store import EventStore
from arp_lite.storage.state_store import StateStore


class ApprovalService:
    def __init__(self, state: StateStore, events: EventStore, *, mode: str = "manual") -> None:
        if mode not in {"auto", "manual"}:
            raise ArpError(f"approval_mode 只能是 auto/manual，收到 {mode!r}")
        self.state = state
        self.events = events
        self.mode = mode

    def require(self, project_id: str, stage: str, *, note: str = "") -> dict[str, Any]:
        existing = self.state.load_approval(project_id, stage)
        if existing:
            if existing["decision"] == "reject":
                raise ArpError(f"阶段 {stage} 已被人工驳回：{existing.get('note', '')}")
            return existing

        if self.mode == "auto":
            record = self.state.save_approval(
                project_id, stage, "approve", note=note or "auto-approved (test/demo mode)"
            )
            self.events.emit(
                "APPROVAL_GRANTED",
                project_id=project_id,
                payload={"stage": stage, "mode": "auto"},
            )
            return record

        self.events.emit(
            "APPROVAL_REQUIRED",
            project_id=project_id,
            payload={"stage": stage},
        )
        raise ApprovalRequired(f"阶段 {stage} 等待人工确认（approve/reject）")

    def decide(self, project_id: str, stage: str, decision: str, *, note: str = "") -> dict[str, Any]:
        if decision not in {"approve", "reject"}:
            raise ArpError(f"decision 只能是 approve/reject，收到 {decision!r}")
        record = self.state.save_approval(project_id, stage, decision, note=note)
        self.events.emit(
            "APPROVAL_GRANTED" if decision == "approve" else "APPROVAL_REJECTED",
            project_id=project_id,
            payload={"stage": stage, "note": note},
        )
        return record
