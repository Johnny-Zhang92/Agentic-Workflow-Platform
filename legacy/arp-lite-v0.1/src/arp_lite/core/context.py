"""模块运行上下文：模型、工具、文件、事件四类公共服务的统一入口。

模块不得自行创建第二套 Artifact Store、状态管理器或模型配置体系。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from arp_lite.core.contracts import ArtifactRef


@runtime_checkable
class EventSink(Protocol):
    async def emit(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        *,
        agent_id: str | None = None,
    ) -> None: ...


@runtime_checkable
class ArtifactStore(Protocol):
    async def put_text(
        self,
        project_id: str,
        artifact_type: str,
        filename: str,
        content: str,
        created_by_module: str,
        *,
        artifact_id: str | None = None,
        created_by_run: str | None = None,
        parent_artifact_id: str | None = None,
    ) -> ArtifactRef: ...

    async def get_text(self, artifact_id: str, *, version: int | None = None) -> str: ...

    async def get_path(self, artifact_id: str, *, version: int | None = None) -> Any: ...


@runtime_checkable
class ModelGatewayLike(Protocol):
    def get_chat_client(self, profile_name: str = "default") -> Any: ...

    def complete(
        self, prompt: str, *, profile_name: str = "default", system: str | None = None
    ) -> str: ...


@runtime_checkable
class ToolRegistryLike(Protocol):
    def call(self, name: str, module_id: str, /, **kwargs: Any) -> Any: ...

    def names_for(self, module_id: str) -> list[str]: ...


class ModuleContext(Protocol):
    artifacts: ArtifactStore
    events: EventSink
    models: Any
    tools: Any
    config: Any


@dataclass
class RuntimeContext:
    """ModuleContext 的运行时实现，由 ContextFactory 构造。"""

    project_id: str
    run_id: str
    module_id: str
    artifacts: ArtifactStore
    events: EventSink
    models: Any
    tools: Any
    config: dict[str, Any] = field(default_factory=dict)
    revision_round: int = 0
    parameters: dict[str, Any] = field(default_factory=dict)

    def get(self, key: str, default: Any = None) -> Any:
        return self.config.get(key, default)
