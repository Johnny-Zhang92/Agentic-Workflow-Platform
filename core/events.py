"""事件写入与查询（SSE 从数据库轮询，保证可回溯）。"""

from __future__ import annotations

from sqlalchemy import select

from core.contracts import build_event
from core.db import EventRow, utcnow


class EventBus:
    def __init__(self, session_factory) -> None:
        self.session_factory = session_factory

    def emit(
        self,
        event_type: str,
        *,
        project_id: str,
        run_id: str,
        stage: str | None = None,
        plugin_id: str | None = None,
        agent_id: str | None = None,
        payload: dict | None = None,
    ) -> dict:
        data = build_event(
            event_type,
            project_id=project_id,
            run_id=run_id,
            stage=stage,
            plugin_id=plugin_id,
            agent_id=agent_id,
            payload=payload,
        )
        data["timestamp"] = utcnow()
        with self.session_factory() as session:
            session.add(
                EventRow(
                    event_id=data["event_id"],
                    project_id=data["project_id"],
                    run_id=data["run_id"],
                    stage=data["stage"] or "",
                    plugin_id=data["plugin_id"] or "",
                    agent_id=data["agent_id"] or "",
                    event_type=data["event_type"],
                    payload=data["payload"],
                    created_at=data["timestamp"],
                )
            )
            session.commit()
        return data

    def list_for_run(self, run_id: str, after_pk: int = 0, limit: int = 500) -> list[dict]:
        with self.session_factory() as session:
            rows = list(
                session.scalars(
                    select(EventRow)
                    .where(EventRow.run_id == run_id, EventRow.pk > after_pk)
                    .order_by(EventRow.pk)
                    .limit(limit)
                )
            )
            return [
                {
                    "pk": row.pk,
                    "event_id": row.event_id,
                    "timestamp": row.created_at,
                    "project_id": row.project_id,
                    "run_id": row.run_id,
                    "stage": row.stage,
                    "plugin_id": row.plugin_id,
                    "agent_id": row.agent_id,
                    "event_type": row.event_type,
                    "payload": row.payload,
                }
                for row in rows
            ]
