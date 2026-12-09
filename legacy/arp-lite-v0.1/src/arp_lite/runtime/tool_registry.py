"""Tool Registry：工具必须显式注册，并按模块授权。

V0.1 明确不向 Agent 暴露：任意 Shell、任意文件系统、任意网络、Docker Socket、
删除项目文件、修改平台状态。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel, Field

from arp_lite.core.contracts import MODULE_IDS
from arp_lite.core.exceptions import ConfigError, ToolPermissionError


class ToolManifest(BaseModel):
    name: str
    description: str
    allowed_modules: list[str] = Field(default_factory=list)
    read_only: bool = True
    timeout_seconds: int = Field(default=30, ge=1, le=3600)


@dataclass
class RegisteredTool:
    manifest: ToolManifest
    fn: Callable[..., Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, RegisteredTool] = {}

    def register(
        self,
        fn: Callable[..., Any],
        *,
        name: str,
        description: str,
        allowed_modules: list[str] | None = None,
        read_only: bool = True,
        timeout_seconds: int = 30,
    ) -> None:
        manifest = ToolManifest(
            name=name,
            description=description,
            allowed_modules=allowed_modules or list(MODULE_IDS),
            read_only=read_only,
            timeout_seconds=timeout_seconds,
        )
        unknown = [m for m in manifest.allowed_modules if m not in MODULE_IDS]
        if unknown:
            raise ConfigError(f"工具 {name} 的 allowed_modules 含非法模块：{unknown}")
        if name in self._tools:
            raise ConfigError(f"工具重复注册：{name}")
        self._tools[name] = RegisteredTool(manifest=manifest, fn=fn)

    def names_for(self, module_id: str) -> list[str]:
        return [
            name
            for name, tool in self._tools.items()
            if module_id in tool.manifest.allowed_modules
        ]

    def manifests(self) -> list[ToolManifest]:
        return [tool.manifest for tool in self._tools.values()]

    def call(self, name: str, module_id: str, /, **kwargs: Any) -> Any:
        tool = self._tools.get(name)
        if tool is None:
            raise ToolPermissionError(f"工具未注册：{name}")
        if module_id not in tool.manifest.allowed_modules:
            raise ToolPermissionError(
                f"模块 {module_id} 无权调用工具 {name}；允许 {tool.manifest.allowed_modules}"
            )
        started = time.monotonic()
        result = tool.fn(**kwargs)
        elapsed = time.monotonic() - started
        if elapsed > tool.manifest.timeout_seconds:
            raise ToolPermissionError(
                f"工具 {name} 超时：{elapsed:.1f}s > {tool.manifest.timeout_seconds}s"
            )
        return result

    async def acall(self, name: str, module_id: str, /, **kwargs: Any) -> Any:
        """异步工具版本；模块在 async run() 中应使用它。"""
        tool = self._tools.get(name)
        if tool is None:
            raise ToolPermissionError(f"工具未注册：{name}")
        if module_id not in tool.manifest.allowed_modules:
            raise ToolPermissionError(
                f"模块 {module_id} 无权调用工具 {name}；允许 {tool.manifest.allowed_modules}"
            )
        started = time.monotonic()
        result = tool.fn(**kwargs)
        if hasattr(result, "__await__"):
            result = await result
        elapsed = time.monotonic() - started
        if elapsed > tool.manifest.timeout_seconds:
            raise ToolPermissionError(
                f"工具 {name} 超时：{elapsed:.1f}s > {tool.manifest.timeout_seconds}s"
            )
        return result

    def __len__(self) -> int:
        return len(self._tools)


def build_default_tools(artifact_store: Any, benchmark_registry: Any) -> ToolRegistry:
    """平台自带的只读科研工具集合。"""
    registry = ToolRegistry()

    async def read_artifact(artifact_id: str) -> str:
        return await artifact_store.get_text(artifact_id)

    def list_benchmarks() -> list[str]:
        return benchmark_registry.list_benchmarks()

    def list_algorithms(benchmark_id: str) -> list[str]:
        return benchmark_registry.list_algorithms(benchmark_id)

    registry.register(
        read_artifact,
        name="read_artifact",
        description="读取已有科研文件（Artifact）的文本内容",
    )
    registry.register(
        list_benchmarks,
        name="list_benchmarks",
        description="列出可用于实验的 Benchmark ID",
    )
    registry.register(
        list_algorithms,
        name="list_algorithms",
        description="列出指定 Benchmark 下已注册的算法 ID",
    )
    return registry
