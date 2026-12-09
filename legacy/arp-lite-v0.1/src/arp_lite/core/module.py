"""模块公共接口。

平台只依赖 manifest 与 run()，不依赖模块内部 Agent 数量、名称或 Workflow 结构。
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from arp_lite.core.context import ModuleContext
from arp_lite.core.contracts import ModuleManifest, ModuleRequest, ModuleResult


@runtime_checkable
class ResearchModule(Protocol):
    @property
    def manifest(self) -> ModuleManifest: ...

    async def run(self, request: ModuleRequest, context: ModuleContext) -> ModuleResult: ...
