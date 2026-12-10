"""插件运行时：构造受控 Context、执行、校验结果、落库。"""

from __future__ import annotations

import asyncio
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from core.contracts import (
    ArtifactRef,
    ExperimentResult,
    PluginManifest,
    PluginRequest,
    PluginResult,
    PluginStatus,
    RevisionTask,
    Stage,
    new_id,
)
from core.db import StageRun, utcnow
from core.events import EventBus
from core.model_gateway import ModelGateway
from core.plugin_registry import LoadedPlugin
from core.plugin_ports import ArtifactPort, CheckpointPort, EventPort, LiteraturePort, ModelPort
from core.runner_client import RunnerClient
from core.settings import Settings


@dataclass
class PluginContext:
    """平台注入给插件的唯一上下文（插件不得越界访问数据库/文件系统）。

    契约 V0.2 起，插件应通过 5 个 Port 访问能力（`artifacts`/`events`/`models`/
    `literature`/`checkpoints`）；下方扁平方法保留一个版本作为过渡。
    """

    settings: Settings
    manifest: PluginManifest
    project_id: str
    run_id: str
    stage: Stage
    action_id: str
    artifact_store: Any
    event_bus: EventBus
    model_gateway: ModelGateway
    runner: RunnerClient
    permissions: frozenset[str] = frozenset()
    deadline_utc: str = ""
    revision_tasks: list[RevisionTask] = field(default_factory=list)
    cancelled: asyncio.Event = field(default_factory=asyncio.Event)

    def __post_init__(self) -> None:
        if not self.permissions:
            self.permissions = frozenset(self.manifest.permissions)
        self._ports = {
            "artifacts": ArtifactPort(self),
            "events": EventPort(self),
            "models": ModelPort(self),
            "literature": LiteraturePort(self),
            "checkpoints": CheckpointPort(),
        }

    # ---------------------------------------------------------------- Ports
    @property
    def artifacts(self) -> ArtifactPort:
        return self._ports["artifacts"]

    @property
    def events(self) -> EventPort:
        return self._ports["events"]

    @property
    def models(self) -> ModelPort:
        return self._ports["models"]

    @property
    def literature(self) -> LiteraturePort:
        return self._ports["literature"]

    @property
    def checkpoints(self) -> CheckpointPort:
        return self._ports["checkpoints"]

    # ---------------------------------------------------------------- 服务（过渡期）
    def emit(self, event_type: str, payload: dict | None = None, agent_id: str | None = None) -> None:
        if "event.publish" not in self.manifest.permissions:
            return
        self.event_bus.emit(
            event_type,
            project_id=self.project_id,
            run_id=self.run_id,
            stage=self.stage.value,
            plugin_id=self.manifest.plugin_id,
            agent_id=agent_id,
            payload=payload,
        )

    def put_text(
        self,
        artifact_type: str,
        filename: str,
        content: str,
        *,
        media_type: str | None = None,
        parent_artifact_ids: list[str] | None = None,
    ) -> ArtifactRef:
        if "artifact.write" not in self.manifest.permissions:
            raise PermissionError(f"{self.manifest.plugin_id} 没有 artifact.write 权限")
        ref = self.artifact_store.put_text(
            project_id=self.project_id,
            run_id=self.run_id,
            artifact_type=artifact_type,
            filename=filename,
            content=content,
            plugin_id=self.manifest.plugin_id,
            plugin_version=self.manifest.version,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
        )
        self.emit(
            "artifact.created",
            {"artifact_id": ref.artifact_id, "artifact_type": ref.artifact_type, "version": ref.version},
        )
        return ref

    def put_bytes(
        self,
        artifact_type: str,
        filename: str,
        data: bytes,
        *,
        media_type: str = "application/octet-stream",
        parent_artifact_ids: list[str] | None = None,
    ) -> ArtifactRef:
        if "artifact.write" not in self.manifest.permissions:
            raise PermissionError(f"{self.manifest.plugin_id} 没有 artifact.write 权限")
        ref = self.artifact_store.put_bytes(
            project_id=self.project_id,
            run_id=self.run_id,
            artifact_type=artifact_type,
            filename=filename,
            content=data,
            plugin_id=self.manifest.plugin_id,
            plugin_version=self.manifest.version,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
        )
        self.emit(
            "artifact.created",
            {"artifact_id": ref.artifact_id, "artifact_type": ref.artifact_type, "version": ref.version},
        )
        return ref

    def read_text(self, artifact_id: str) -> str:
        if "artifact.read" not in self.manifest.permissions:
            raise PermissionError(f"{self.manifest.plugin_id} 没有 artifact.read 权限")
        row = self.artifact_store.get_meta(artifact_id)
        if row is None:
            raise FileNotFoundError(f"artifact 不存在：{artifact_id}")
        return self.artifact_store.read_text(row)

    def llm(self, prompt: str, *, system: str = "", json_mode: bool = False) -> str:
        if "model.invoke" not in self.manifest.permissions:
            raise PermissionError(f"{self.manifest.plugin_id} 没有 model.invoke 权限")
        return self.model_gateway.complete(prompt, system=system, json_mode=json_mode)

    def run_experiment(self, spec) -> ExperimentResult:
        if "experiment.execute" not in self.manifest.permissions:
            raise PermissionError(f"{self.manifest.plugin_id} 没有 experiment.execute 权限")
        return self.runner.submit(spec)

    def search_corpus(self, query: str, top_k: int = 5) -> list[dict]:
        """语料内检索（契约冻结 §10）：仅搜索教师提供的 corpus/ 目录。"""
        if "literature.search" not in self.manifest.permissions:
            return []
        corpus = self.settings.corpus_dir
        if not corpus.exists():
            return []
        terms = [t for t in query.lower().replace("，", " ").replace(",", " ").split() if t]
        hits = []
        for path in corpus.glob("*.md"):
            text = path.read_text(encoding="utf-8", errors="replace")
            score = sum(text.lower().count(term) for term in terms)
            if score:
                hits.append(
                    {
                        "doc_id": path.stem,
                        "title": path.stem,
                        "score": float(score),
                        "snippet": text[:300],
                        "path": str(path.name),
                    }
                )
        hits.sort(key=lambda item: item["score"], reverse=True)
        return hits[:top_k]


class PluginRuntime:
    def __init__(
        self,
        settings: Settings,
        session_factory,
        artifact_store,
        events: EventBus,
        models: ModelGateway,
        runner: RunnerClient,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.artifact_store = artifact_store
        self.events = events
        self.models = models
        self.runner = runner

    # ------------------------------------------------------------------ 执行
    def execute(
        self,
        *,
        project_id: str,
        run_id: str,
        stage: Stage,
        loaded: LoadedPlugin,
        input_artifacts: list[ArtifactRef],
        task_description: str = "",
        parameters: dict[str, Any] | None = None,
        revision_tasks: list[RevisionTask] | None = None,
        action_id: str | None = None,
    ) -> PluginResult:
        manifest = loaded.manifest
        action_id = action_id or new_id("act")
        stage_row = StageRun(
            id=new_id("stage"),
            run_id=run_id,
            stage=stage.value,
            plugin_id=manifest.plugin_id,
            plugin_version=manifest.version,
            action_id=action_id,
            status="RUNNING",
            result_json={},
            started_at=utcnow(),
        )
        with self.session_factory() as session:
            session.add(stage_row)
            session.commit()

        self.events.emit(
            "stage.started",
            project_id=project_id,
            run_id=run_id,
            stage=stage.value,
            plugin_id=manifest.plugin_id,
            payload={"action_id": action_id, "plugin_version": manifest.version},
        )

        request = PluginRequest(
            project_id=project_id,
            run_id=run_id,
            stage=stage,
            plugin_id=manifest.plugin_id,
            action_id=action_id,
            task_description=task_description,
            input_artifacts=input_artifacts,
            parameters=parameters or {},
            revision_tasks=revision_tasks or [],
        )
        timeout = int(manifest.timeouts.get("default_seconds", request.timeout_seconds))
        deadline = datetime.now(timezone.utc) + timedelta(seconds=timeout)
        context = PluginContext(
            settings=self.settings,
            manifest=manifest,
            project_id=project_id,
            run_id=run_id,
            stage=stage,
            action_id=action_id,
            artifact_store=self.artifact_store,
            event_bus=self.events,
            model_gateway=self.models,
            runner=self.runner,
            permissions=frozenset(manifest.permissions),
            deadline_utc=deadline.isoformat(timespec="seconds"),
            revision_tasks=revision_tasks or [],
        )

        try:
            result = asyncio.run(asyncio.wait_for(loaded.instance.run(request, context), timeout=timeout))
            self._validate(result, request)
            status_value = result.status.value
            error = result.error_message
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            result = PluginResult(
                request_id=request.request_id,
                project_id=project_id,
                run_id=run_id,
                action_id=action_id,
                plugin_id=manifest.plugin_id,
                status=PluginStatus.FAILED,
                error_code=type(exc).__name__,
                error_message=str(exc)[:800],
            )
            status_value = result.status.value
            error = result.error_message
            self.events.emit(
                "stage.failed",
                project_id=project_id,
                run_id=run_id,
                stage=stage.value,
                plugin_id=manifest.plugin_id,
                payload={"error": result.error_message},
            )

        with self.session_factory() as session:
            row = session.get(StageRun, stage_row.id)
            if row:
                row.status = status_value
                row.result_json = result.model_dump()
                row.finished_at = utcnow()
                session.commit()
        if status_value == "COMPLETED":
            self.events.emit(
                "stage.completed",
                project_id=project_id,
                run_id=run_id,
                stage=stage.value,
                plugin_id=manifest.plugin_id,
                payload={"summary": result.summary[:300], "artifacts": len(result.artifacts)},
            )
        return result

    # ------------------------------------------------------------------ 校验
    @staticmethod
    def _validate(result: Any, request: PluginRequest) -> None:
        if not isinstance(result, PluginResult):
            raise TypeError(f"插件必须返回 PluginResult，收到 {type(result).__name__}")
        if result.run_id != request.run_id or result.plugin_id != request.plugin_id:
            raise ValueError("插件返回的 run_id / plugin_id 与请求不一致")
        if result.status is PluginStatus.COMPLETED and not (result.artifacts or result.summary):
            raise ValueError("COMPLETED 结果必须带 artifacts 或 summary")
        for task in result.revision_tasks:
            if task.project_id != request.project_id:
                raise ValueError("RevisionTask.project_id 与请求不一致")
