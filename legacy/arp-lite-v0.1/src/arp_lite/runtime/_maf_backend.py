"""真实 Microsoft Agent Framework 后端（仅此文件直接依赖 MAF）。

注意：本文件**不能**使用 `from __future__ import annotations`。
MAF 1.x 在 `@handler` 装饰时校验 `WorkflowContext[...]` 注解，如果注解被延迟成字符串，
校验会直接失败（ValueError: Handler parameter 'ctx' must be annotated as WorkflowContext）。
"""

import inspect
from typing import Any, Awaitable, Callable, Sequence

from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler
from typing_extensions import Never

StepFn = Callable[[str], "str | Awaitable[str]"]


async def _maybe_await(value: Any) -> str:
    if inspect.isawaitable(value):
        return await value
    return str(value)


def build_linear(steps: Sequence[tuple[str, StepFn]]) -> Any:
    """把若干 (name, fn) 串成 MAF 图，返回可 run 的 Workflow。"""
    if not steps:
        raise ValueError("workflow 至少需要一个步骤")

    executors: list[Any] = []
    for index, (name, fn) in enumerate(steps):
        last = index == len(steps) - 1

        class _StepExecutor(Executor):  # type: ignore[misc, valid-type]
            def __init__(self, _name: str = name, _fn: StepFn = fn, _last: bool = last) -> None:
                super().__init__(id=_name)
                self._fn = _fn
                self._last = _last

            @handler
            async def handle(self, text: str, ctx: WorkflowContext[str, Never]) -> None:
                output = await _maybe_await(self._fn(text))
                if self._last:
                    await ctx.yield_output(output)
                else:
                    await ctx.send_message(output)

        executors.append(_StepExecutor())

    builder = WorkflowBuilder(start_executor=executors[0])
    for left, right in zip(executors, executors[1:]):
        builder = builder.add_edge(left, right)
    return builder.build()


def extract_output(events: Any) -> str:
    """从 workflow.run() 返回的事件列表里取最后一个 output 事件。"""
    if isinstance(events, str):
        return events
    text = getattr(events, "text", None)
    if text is not None:
        return str(text)
    output = None
    for event in events or []:
        if getattr(event, "type", None) == "output":
            output = getattr(event, "data", None)
    if output is None:
        raise RuntimeError(f"MAF workflow 没有产生 output 事件：{events!r}")
    return str(output)


async def run_linear(workflow: Any, value: str) -> str:
    events = await workflow.run(value)
    return extract_output(events)
