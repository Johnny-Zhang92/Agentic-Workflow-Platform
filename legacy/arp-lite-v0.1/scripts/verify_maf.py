"""验证 Microsoft Agent Framework 1.26.0 的 Python WorkflowBuilder 是否可用。

在服务器上运行：
    uv run python scripts/verify_maf.py

只做最小验证：两个 Executor、一条边、消息传递、最终输出。
"""

import asyncio
import sys


def main() -> int:
    try:
        from typing_extensions import Never

        from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler
    except Exception as exc:  # noqa: BLE001
        print(f"MAF_IMPORT_FAIL: {type(exc).__name__}: {exc}")
        return 2

    class NormalizeExecutor(Executor):
        @handler
        async def process(self, text: str, ctx: WorkflowContext[str, Never]) -> None:
            await ctx.send_message(text.strip().upper())

    class OutputExecutor(Executor):
        @handler
        async def process(self, text: str, ctx: WorkflowContext[Never, str]) -> None:
            await ctx.yield_output(f"[{text}]")

    normalize = NormalizeExecutor(id="normalize")
    output = OutputExecutor(id="output")
    workflow = (
        WorkflowBuilder(start_executor=normalize)
        .add_edge(normalize, output)
        .build()
    )

    async def run() -> None:
        result = await workflow.run("  arp-lite maf check  ")
        text = getattr(result, "text", None) or getattr(result, "output", None) or result
        print(f"WORKFLOW_RESULT: {text!r}")

    try:
        asyncio.run(run())
    except Exception as exc:  # noqa: BLE001
        print(f"WORKFLOW_FAIL: {type(exc).__name__}: {exc}")
        return 3
    print("MAF_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
