"""事件与运行日志：JSONL 追加写，不允许改动历史记录。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from arp_lite.core.events import make_event, utc_now
from arp_lite.storage.fsutil import append_jsonl, ensure_dir, read_jsonl


class EventStore:
    """项目事件流（events.jsonl）+ 每次运行的结构化日志（logs/{project}/{run}.jsonl）。"""

    def __init__(self, state_root: Path | str, log_root: Path | str) -> None:
        self.state_root = Path(state_root).resolve()
        self.log_root = Path(log_root).resolve()
        ensure_dir(self.state_root / "projects")
        ensure_dir(self.log_root)

    # ------------------------------------------------------------ 事件
    def emit(
        self,
        event_type: str,
        *,
        project_id: str,
        run_id: str | None = None,
        module_id: str | None = None,
        agent_id: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        event = make_event(
            event_type,
            project_id=project_id,
            run_id=run_id,
            module_id=module_id,
            agent_id=agent_id,
            payload=payload,
        )
        path = self.state_root / "projects" / project_id / "events.jsonl"
        append_jsonl(path, event)
        return event

    def read_events(self, project_id: str) -> list[dict[str, Any]]:
        return read_jsonl(self.state_root / "projects" / project_id / "events.jsonl")

    # ------------------------------------------------------------ 日志
    def log(
        self,
        *,
        project_id: str,
        run_id: str,
        module_id: str | None,
        event_type: str,
        message: str,
        level: str = "INFO",
        duration_ms: int = 0,
        agent_id: str | None = None,
        **extra: Any,
    ) -> dict[str, Any]:
        record = {
            "timestamp": utc_now(),
            "level": level,
            "project_id": project_id,
            "run_id": run_id,
            "module_id": module_id,
            "agent_id": agent_id,
            "event_type": event_type,
            "message": message,
            "duration_ms": duration_ms,
        }
        record.update(extra)
        append_jsonl(self.log_root / project_id / f"{run_id}.jsonl", record)
        return record

    def read_log(self, project_id: str, run_id: str) -> list[dict[str, Any]]:
        return read_jsonl(self.log_root / project_id / f"{run_id}.jsonl")


class ProjectEventSink:
    """绑定到某次 run 的 EventSink，供模块在内部调用。"""

    def __init__(
        self,
        store: EventStore,
        *,
        project_id: str,
        run_id: str,
        module_id: str,
    ) -> None:
        self._store = store
        self._project_id = project_id
        self._run_id = run_id
        self._module_id = module_id

    async def emit(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        *,
        agent_id: str | None = None,
    ) -> None:
        self._store.emit(
            event_type,
            project_id=self._project_id,
            run_id=self._run_id,
            module_id=self._module_id,
            agent_id=agent_id,
            payload=payload,
        )
        self._store.log(
            project_id=self._project_id,
            run_id=self._run_id,
            module_id=self._module_id,
            event_type=event_type,
            message=event_type.lower(),
            agent_id=agent_id,
        )
