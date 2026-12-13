"""Workflow Run Manager：把 Workflow Spec 变成一次可暂停、可恢复的运行。

一次运行 = Spec 快照 + MAF checkpoint + 产品事件流。门禁（Gate 节点）让运行停在
`WAITING_APPROVAL`，审批后从 checkpoint 续跑；执行线程在门禁处结束，所以进程重启
不影响恢复（PoC-01 已验证）。

与旧 orchestrator 的关系：这里的运行不在 `research_runs` 里，避免和四阶段状态机
纠缠；Phase 3 再把两条线合并。
"""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from core.contracts import new_id
from core.db import WorkflowRunRow, utcnow
from core.events import EventBus
from core.plugin_bridge import RunContext
from core.spec_compiler import GateRejected, NodeHandler, compile_workflow
from core.workflow_spec import WorkflowSpec

HandlersFor = Callable[[WorkflowSpec, RunContext], Mapping[str, NodeHandler]]

RUNNING = "RUNNING"
WAITING_APPROVAL = "WAITING_APPROVAL"
COMPLETED = "COMPLETED"
REJECTED = "REJECTED"
FAILED = "FAILED"

# 编译器 sink 事件 -> 平台事件（复用前端既有 EVENT_STYLE，不改前端）
_SINK_TO_EVENT = {
    "node.started": "stage.started",
    "node.completed": "stage.completed",
    "node.failed": "stage.failed",
    "gate.pending": "approval.required",
    "gate.resolved": "approval.resolved",
}


class RunManagerError(RuntimeError):
    pass


class WorkflowRunManager:
    def __init__(
        self,
        session_factory: Any,
        events: EventBus,
        *,
        checkpoint_root: Path,
        handlers_for: HandlersFor,
        artifact_store: Any | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.events = events
        self.checkpoint_root = Path(checkpoint_root)
        self.handlers_for = handlers_for
        self.artifact_store = artifact_store
        self.checkpoint_root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ 对外
    def start(self, project_id: str, spec: WorkflowSpec, workflow_input: dict[str, Any]) -> dict[str, Any]:
        run_id = new_id("wfr")
        with self.session_factory() as session:
            session.add(
                WorkflowRunRow(
                    id=run_id,
                    project_id=project_id,
                    workflow_id=spec.id,
                    spec_json=spec.model_dump(mode="json"),
                    input_json=workflow_input,
                    status=RUNNING,
                    output_json={},
                    pending_json=[],
                    checkpoint_id="",
                    error="",
                    created_at=utcnow(),
                    updated_at=utcnow(),
                )
            )
            session.commit()

        self.events.emit(
            "run.started",
            project_id=project_id,
            run_id=run_id,
            stage="WORKFLOW",
            payload={
                "workflow_id": spec.id,
                "workflow_version": spec.version,
                "nodes": [node.id for node in spec.nodes],
                "gates": [node.id for node in spec.gates()],
            },
        )
        self._spawn(run_id)
        return self.get(run_id) or {}

    def approve(self, run_id: str, request_id: str, approved: bool) -> dict[str, Any]:
        row = self._row(run_id)
        if row is None:
            raise RunManagerError(f"运行不存在：{run_id}")
        if row.status != WAITING_APPROVAL:
            raise RunManagerError(f"当前状态 {row.status} 不在等待审批")
        pending = [item for item in (row.pending_json or []) if item.get("request_id") == request_id]
        if not pending:
            waiting = [item.get("request_id") for item in (row.pending_json or [])]
            raise RunManagerError(f"没有待处理的请求 {request_id}；当前等待 {waiting}")
        if not row.checkpoint_id:
            raise RunManagerError("缺少 checkpoint，无法恢复")

        with self.session_factory() as session:
            current = session.get(WorkflowRunRow, run_id)
            if current is not None:
                current.status = RUNNING
                current.updated_at = utcnow()
                session.commit()

        self._spawn(run_id, request_id=request_id, approved=approved)
        return self.get(run_id) or {}

    def get(self, run_id: str) -> dict[str, Any] | None:
        row = self._row(run_id)
        return _to_dict(row) if row else None

    def list_for_project(self, project_id: str, limit: int = 20) -> list[dict[str, Any]]:
        from sqlalchemy import select

        with self.session_factory() as session:
            rows = list(
                session.scalars(
                    select(WorkflowRunRow)
                    .where(WorkflowRunRow.project_id == project_id)
                    .order_by(WorkflowRunRow.created_at.desc())
                    .limit(limit)
                )
            )
            return [_to_dict(row) for row in rows]

    # ------------------------------------------------------------------ 执行
    def _spawn(self, run_id: str, *, request_id: str | None = None, approved: bool = False) -> None:
        thread = threading.Thread(
            target=self._execute_sync,
            args=(run_id, request_id, approved),
            daemon=True,
            name=f"wfr-{run_id}",
        )
        thread.start()

    def _execute_sync(self, run_id: str, request_id: str | None, approved: bool) -> None:
        try:
            asyncio.run(self._execute(run_id, request_id, approved))
        except Exception as exc:  # noqa: BLE001 - 兜底，避免线程静默死掉
            self._fail(run_id, f"{type(exc).__name__}: {exc}")

    async def _execute(self, run_id: str, request_id: str | None, approved: bool) -> None:
        row = self._row(run_id)
        if row is None:
            return
        spec = WorkflowSpec.model_validate(row.spec_json)
        context = RunContext(
            project_id=row.project_id, run_id=run_id, spec=spec, input=dict(row.input_json or {})
        )
        handlers = dict(self.handlers_for(spec, context))

        sink = lambda event: self._on_sink(run_id, row.project_id, spec, event)  # noqa: E731
        workflow = compile_workflow(
            spec,
            handlers,
            sink=sink,
            checkpoint_storage=self._storage(run_id),
        )

        responses = {request_id: approved} if request_id else None
        try:
            # 恢复时不能再带 message：MAF 要求 message 与 responses 二选一
            result = await workflow.run(
                None if responses else row.input_json,
                checkpoint_id=row.checkpoint_id or None,
                responses=responses,
            )
        except GateRejected as exc:
            self._finish(run_id, REJECTED, error=str(exc)[:500])
            self.events.emit(
                "run.failed",
                project_id=row.project_id,
                run_id=run_id,
                stage="WORKFLOW",
                payload={"reason": "gate rejected", "gate": exc.node_id},
            )
            return

        pending = [
            {
                "request_id": getattr(event, "request_id", None) or _request_node(event),
                "prompt": str((getattr(event, "data", None) or {}).get("prompt", ""))[:200]
                if isinstance(getattr(event, "data", None), dict)
                else "",
            }
            for event in result.get_request_info_events()
        ]
        outputs = result.get_outputs()

        if pending:
            self._finish(
                run_id,
                WAITING_APPROVAL,
                pending=pending,
                checkpoint_id=workflow.get_last_checkpoint_id() or "",
            )
            return

        self._finish(
            run_id,
            COMPLETED,
            output=outputs[0] if outputs else {},
            checkpoint_id=workflow.get_last_checkpoint_id() or "",
        )
        self.events.emit(
            "run.completed",
            project_id=row.project_id,
            run_id=run_id,
            stage="WORKFLOW",
            payload={"workflow_id": spec.id, "outputs": len(outputs)},
        )

    # ------------------------------------------------------------------ 内部
    def _on_sink(self, run_id: str, project_id: str, spec: WorkflowSpec, event: dict[str, Any]) -> None:
        kind = str(event.get("type"))
        mapping = _SINK_TO_EVENT.get(kind)
        if mapping is None:
            return
        node_id = str(event.get("node_id", ""))

        if kind == "node.completed":
            self._maybe_write_artifact(run_id, project_id, spec, event)

        # result 只在平台内部用于产物落库，不进事件流
        payload = {
            key: value
            for key, value in event.items()
            if key not in {"type", "node_id", "result"}
        }
        payload["node_id"] = node_id
        self.events.emit(
            mapping,
            project_id=project_id,
            run_id=run_id,
            stage=str(event.get("kind", ""))[:20] or "WORKFLOW",
            payload=payload,
        )

    def _maybe_write_artifact(
        self, run_id: str, project_id: str, spec: WorkflowSpec, event: dict[str, Any]
    ) -> None:
        """节点声明了 `config.artifact` 时，把它产出的文本写成平台产物。"""
        if self.artifact_store is None:
            return
        node_id = str(event.get("node_id", ""))
        node = next((item for item in spec.nodes if item.id == node_id), None)
        if node is None:
            return
        config = (node.config or {}).get("artifact")
        if not isinstance(config, dict):
            return
        result = event.get("result") or {}
        text = result.get("text") or result.get("summary") if isinstance(result, dict) else None
        body = f"# {node.title or node.id}\n\n## {config.get('section') or '内容'}\n\n{text or json.dumps(result, ensure_ascii=False)}\n"
        ref = self.artifact_store.put_text(
            project_id=project_id,
            run_id=run_id,
            artifact_type=str(config.get("type") or "workflow_output"),
            filename=str(config.get("filename") or "workflow-output.md"),
            content=body,
            plugin_id="arp.workflow",
            plugin_version=spec.version,
            media_type="text/markdown",
        )
        self.events.emit(
            "artifact.created",
            project_id=project_id,
            run_id=run_id,
            stage="WORKFLOW",
            payload={
                "artifact_id": ref.artifact_id,
                "artifact_type": ref.artifact_type,
                "version": ref.version,
                "node_id": node.id,
            },
        )

    def _storage(self, run_id: str):
        from agent_framework import FileCheckpointStorage

        return FileCheckpointStorage(self.checkpoint_root / run_id)

    def _row(self, run_id: str) -> WorkflowRunRow | None:
        with self.session_factory() as session:
            return session.get(WorkflowRunRow, run_id)

    def _finish(
        self,
        run_id: str,
        status: str,
        *,
        output: dict[str, Any] | None = None,
        pending: list[dict[str, Any]] | None = None,
        checkpoint_id: str | None = None,
        error: str = "",
    ) -> None:
        with self.session_factory() as session:
            row = session.get(WorkflowRunRow, run_id)
            if row is None:
                return
            row.status = status
            if output is not None:
                row.output_json = output
            if pending is not None:
                row.pending_json = pending
            if checkpoint_id is not None:
                row.checkpoint_id = checkpoint_id
            row.error = error
            row.updated_at = utcnow()
            session.commit()

    def _fail(self, run_id: str, message: str) -> None:
        row = self._row(run_id)
        self._finish(run_id, FAILED, error=message[:1000])
        if row is not None:
            self.events.emit(
                "run.failed",
                project_id=row.project_id,
                run_id=run_id,
                stage="WORKFLOW",
                payload={"error": message[:500]},
            )


def _request_node(event: Any) -> str:
    data = getattr(event, "data", None)
    if isinstance(data, dict):
        return str(data.get("node_id", ""))
    return ""


def _to_dict(row: WorkflowRunRow) -> dict[str, Any]:
    return {
        "run_id": row.id,
        "project_id": row.project_id,
        "workflow_id": row.workflow_id,
        "status": row.status,
        "input": row.input_json or {},
        "output": row.output_json or {},
        "pending": row.pending_json or [],
        "checkpoint_id": row.checkpoint_id,
        "error": row.error,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }
