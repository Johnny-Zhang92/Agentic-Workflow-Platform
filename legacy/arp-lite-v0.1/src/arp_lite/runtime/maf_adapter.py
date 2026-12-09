"""MAF 适配层：全项目唯一对外暴露的 MAF 入口。

两种后端：
- inprocess（默认）：离线可测的顺序执行器；
- agent_framework：设置 ARP_USE_MAF=1 且已安装 agent-framework 时启用，
  实际图构建在 `_maf_backend.py`（该文件不能使用延迟注解）。

P0 必须先跑 `python scripts/verify_maf.py` 确认真实 MAF 路径可用，再让学生写模块。
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Sequence

try:  # pragma: no cover - 取决于运行环境
    import agent_framework  # noqa: F401

    HAS_MAF = True
    MAF_VERSION = getattr(agent_framework, "__version__", "unknown")
except Exception:  # noqa: BLE001
    HAS_MAF = False
    MAF_VERSION = None

StepFn = Callable[[str], str | Awaitable[str]]


@dataclass(slots=True)
class Step:
    name: str
    fn: StepFn


def backend_name() -> str:
    if HAS_MAF and os.environ.get("ARP_USE_MAF") == "1":
        return "agent_framework"
    return "inprocess"


async def _maybe_await(value: str | Awaitable[str]) -> str:
    if hasattr(value, "__await__"):
        return await value  # type: ignore[misc]
    return value


class InProcessWorkflow:
    """离线兜底的顺序执行器，语义与 MAF 的线性 workflow 一致。"""

    def __init__(self, steps: Sequence[Step]) -> None:
        if not steps:
            raise ValueError("workflow 至少需要一个步骤")
        self.steps = list(steps)

    async def run(self, value: str) -> str:
        current = value
        for step in self.steps:
            current = await _maybe_await(step.fn(current))
        return current


def build_linear_workflow(steps: Sequence[Step], *, backend: str = "auto") -> Any:
    """构造顺序工作流。backend=auto 时按环境判断，显式 maf 失败会抛出。"""
    use_maf = backend == "maf" or (
        backend == "auto" and HAS_MAF and os.environ.get("ARP_USE_MAF") == "1"
    )
    if use_maf:
        try:
            from arp_lite.runtime import _maf_backend
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"真实 MAF 后端不可用：{exc}。请先运行 scripts/verify_maf.py。"
            ) from exc
        return _maf_backend.build_linear([(step.name, step.fn) for step in steps])
    return InProcessWorkflow(steps)


async def run_workflow(workflow: Any, value: str) -> str:
    if isinstance(workflow, InProcessWorkflow):
        return await workflow.run(value)
    from arp_lite.runtime import _maf_backend

    return await _maf_backend.run_linear(workflow, value)
