"""契约 V0.2 §3.4：插件唯一能力入口的 5 个 Port 实现。

设计：
- 每个 Port 在方法入口校验 `context.permissions`，未授予时抛 `PermissionDenied`；
- 所有 Port 都委托给 `PluginContext` 的既有实现，避免复制业务逻辑；
- 旧扁平方法（`context.put_text` 等）保留一个版本作为过渡，二者行为一致。
"""

from __future__ import annotations

import asyncio
from typing import Any

from core.contracts import ArtifactRef, new_id


class PermissionDenied(PermissionError):
    """插件调用了未授予的能力（契约 §2.2、§3.4）。"""

    def __init__(self, permission: str) -> None:
        super().__init__(f"未获授予权限：{permission}")
        self.permission = permission


class _Port:
    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx

    def _require(self, permission: str) -> None:
        perms = getattr(self._ctx, "permissions", frozenset()) or frozenset(
            self._ctx.manifest.permissions
        )
        if permission not in perms:
            raise PermissionDenied(permission)


class ArtifactPort(_Port):
    def put_text(
        self,
        artifact_type: str,
        filename: str,
        text: str,
        *,
        media_type: str = "text/markdown",
        parent_artifact_ids: list[str] | None = None,
    ) -> ArtifactRef:
        self._require("artifact.write")
        return self._ctx.put_text(
            artifact_type,
            filename,
            text,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
        )

    def put_bytes(
        self,
        artifact_type: str,
        filename: str,
        data: bytes,
        *,
        media_type: str = "application/octet-stream",
        parent_artifact_ids: list[str] | None = None,
    ) -> ArtifactRef:
        self._require("artifact.write")
        return self._ctx.put_bytes(
            artifact_type,
            filename,
            data,
            media_type=media_type,
            parent_artifact_ids=parent_artifact_ids,
        )

    def read_text(self, artifact_id: str, *, max_bytes: int = 2_000_000) -> str:
        self._require("artifact.read")
        return self._ctx.read_text(artifact_id)

    def stat(self, artifact_id: str) -> ArtifactRef:
        self._require("artifact.read")
        row = self._ctx.artifact_store.get_meta(artifact_id)
        if row is None:
            raise FileNotFoundError(f"artifact 不存在：{artifact_id}")
        return ArtifactRef(**row.to_ref())


class EventPort(_Port):
    def emit(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        *,
        agent_id: str | None = None,
    ) -> None:
        self._require("event.publish")
        self._ctx.event_bus.emit(
            event_type,
            project_id=self._ctx.project_id,
            run_id=self._ctx.run_id,
            stage=self._ctx.stage.value,
            plugin_id=self._ctx.manifest.plugin_id,
            agent_id=agent_id,
            payload=payload or {},
        )


class ModelPort(_Port):
    async def complete(
        self,
        prompt: str,
        *,
        system: str = "",
        json_mode: bool = False,
        profile: str = "default",
    ) -> str:
        self._require("model.invoke")
        return await asyncio.to_thread(self._ctx.llm, prompt, system=system, json_mode=json_mode)

    def client(self) -> Any:
        """返回给 MAF `Agent(client=...)` 的最小适配器。

        【待验证】该适配器按 OpenAI ChatClient 的 `get_response` 形态实现，
        尚未在 `agent-framework` 上实测（D-05）。若 MAF 版本不兼容，
        请退回 `await context.models.complete(...)`。
        """
        self._require("model.invoke")
        return GatewayChatClient(self._ctx)


class GatewayChatClient:
    """把平台 Model Gateway 包装成 MAF Agent 可接受的 ChatClient（待验证）。"""

    def __init__(self, ctx: Any) -> None:
        self._ctx = ctx

    async def get_response(self, messages: Any, **_: Any) -> Any:
        prompt = _flatten(messages)
        text = await asyncio.to_thread(self._ctx.llm, prompt)
        return _ChatResponse(text)


class _ChatResponse:
    def __init__(self, text: str) -> None:
        self.text = text
        self.messages: list[Any] = []

    def __str__(self) -> str:
        return self.text


class LiteraturePort(_Port):
    def search(
        self,
        query: str,
        *,
        top_k: int = 5,
        year_from: int | None = None,
    ) -> list[dict[str, Any]]:
        self._require("literature.search")
        return self._ctx.search_corpus(query, top_k=top_k)


class CheckpointPort:
    """插件内部检查点（仅单次 run 内有效，不替代平台 checkpoint）。"""

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}

    def save(self, state: dict[str, Any]) -> str:
        checkpoint_id = new_id("ckp")
        self._store[checkpoint_id] = dict(state)
        return checkpoint_id

    def load(self, checkpoint_id: str) -> dict[str, Any]:
        if checkpoint_id not in self._store:
            raise KeyError(f"checkpoint 不存在：{checkpoint_id}")
        return dict(self._store[checkpoint_id])


def _flatten(messages: Any) -> str:
    """把 MAF/OpenAI 形态的消息压平成提示词（仅供适配器使用）。"""
    if isinstance(messages, str):
        return messages
    parts: list[str] = []
    for item in messages or []:
        if isinstance(item, str):
            parts.append(item)
        elif isinstance(item, dict):
            parts.append(str(item.get("content", "")))
        else:
            parts.append(str(getattr(item, "text", item)))
    return "\n".join(p for p in parts if p)
