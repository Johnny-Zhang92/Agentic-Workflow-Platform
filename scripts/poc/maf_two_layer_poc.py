"""Phase 0 PoC: MAF two-layer workflow + human gate + cross-process resume.

Answers three questions the V3.0 plan depends on:

1. Can a plugin workflow be embedded as a node of a parent workflow
   (WorkflowExecutor), and do its events/outputs surface correctly?
2. Can a human gate inside a *sub*-workflow reach the parent run
   (pause with pending request)?
3. Can a fresh process resume from a checkpoint and finish the gate?

Usage:
    python scripts/poc/maf_two_layer_poc.py pause            # run until the gate
    python scripts/poc/maf_two_layer_poc.py resume           # new process, same state dir
    python scripts/poc/maf_two_layer_poc.py pause --propagate
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

from agent_framework import (
    Executor,
    FileCheckpointStorage,
    WorkflowBuilder,
    WorkflowContext,
    WorkflowExecutor,
    handler,
    response_handler,
)

STATE_DIR = Path("/tmp/maf-poc-state")
STATE_FILE = STATE_DIR / "gate.json"
CRITICS = (("critic.literature", 0.30), ("critic.method", 0.25), ("critic.risk", 0.20))


# --------------------------------------------------------------------------- plugin A: 3-way fan-out
class Seed(Executor):
    def __init__(self) -> None:
        super().__init__(id="idea.seed")

    @handler
    async def run(self, idea: str, ctx: WorkflowContext[dict]) -> None:
        await ctx.send_message({"idea": idea, "t0": time.perf_counter()})


class Critic(Executor):
    def __init__(self, critic_id: str, delay: float) -> None:
        super().__init__(id=critic_id)
        self.delay = delay

    @handler
    async def run(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        started = time.perf_counter()
        await asyncio.sleep(self.delay)
        await ctx.send_message(
            {
                "critic": self.id,
                "text": f"{self.id} 意见（{int((time.perf_counter() - started) * 1000)}ms）",
                "t0": message.get("t0", started),
            }
        )


class EvidenceAggregator(Executor):
    def __init__(self) -> None:
        super().__init__(id="idea.evidence")

    @handler
    async def collect(self, messages: list[dict], ctx: WorkflowContext[dict]) -> None:
        # fan-in 边组会把所有上游消息聚成 list 一次性送入
        wall_ms = int((time.perf_counter() - messages[0]["t0"]) * 1000) if messages else 0
        # 插件边界的产物用 yield_output 声明；父图的 WorkflowExecutor 会把它作为
        # 消息转交给下一节点（allow_direct_output=False 时）。
        await ctx.yield_output(
            {
                "stage": "IDEA",
                "critics": [item["critic"] for item in messages],
                "evidence": [item["text"] for item in messages],
                "parallel_wall_ms": wall_ms,
            }
        )


# --------------------------------------------------------------------------- plugin B: human gate
class PlanDrafter(Executor):
    def __init__(self) -> None:
        super().__init__(id="research.plan")

    @handler
    async def run(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        await ctx.send_message(
            {
                "stage": "RESEARCH",
                "plan": f"基于 {len(message.get('evidence', []))} 条评审意见设计的最小实验",
                "evidence": message.get("evidence", []),
                "reviewed": message.get("critics", []),
            }
        )


class HumanGate(Executor):
    def __init__(self) -> None:
        super().__init__(id="research.gate")

    @handler
    async def ask(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        ctx.set_state("pending", message)
        await ctx.request_info(
            {"question": "确认研究方案？", "plan": message.get("plan", "")},
            response_type=bool,
            request_id="gate.research",
        )

    @response_handler
    async def on_answer(
        self,
        original: Any,
        answer: bool,
        ctx: WorkflowContext[dict],
    ) -> None:
        pending = ctx.get_state("pending", {}) or {}
        await ctx.send_message({**pending, "approved": bool(answer)})


class Finalizer(Executor):
    def __init__(self) -> None:
        super().__init__(id="research.finalize")

    @handler
    async def run(self, message: dict, ctx: WorkflowContext[dict]) -> None:
        await ctx.yield_output(
            {
                "stage": "DONE",
                "approved": message.get("approved", False),
                "final": f"{message.get('plan', '')}｜审批={'通过' if message.get('approved') else '未通过'}",
            }
        )


# --------------------------------------------------------------------------- graph assembly
def build_plugin_idea() -> Any:
    seed = Seed()
    critics = [Critic(cid, delay) for cid, delay in CRITICS]
    aggregator = EvidenceAggregator()
    builder = WorkflowBuilder(name="plugin.idea", start_executor=seed)
    builder.add_fan_out_edges(seed, critics)
    builder.add_fan_in_edges(critics, aggregator)
    return builder.build()


def build_plugin_research() -> Any:
    drafter, gate, finalizer = PlanDrafter(), HumanGate(), Finalizer()
    builder = WorkflowBuilder(name="plugin.research", start_executor=drafter)
    builder.add_chain([drafter, gate, finalizer])
    return builder.build()


class Intake(Executor):
    def __init__(self) -> None:
        super().__init__(id="parent.intake")

    @handler
    async def run(self, idea: str, ctx: WorkflowContext[str]) -> None:
        await ctx.send_message(idea)


def build_parent(storage: FileCheckpointStorage, *, propagate_request: bool) -> Any:
    # allow_direct_output=False：子工作流的 yield_output 会作为消息交给父图下一节点
    idea = WorkflowExecutor(build_plugin_idea(), id="plugin.idea", allow_direct_output=False)
    research = WorkflowExecutor(
        build_plugin_research(),
        id="plugin.research",
        allow_direct_output=True,
        propagate_request=propagate_request,
    )
    intake = Intake()
    builder = WorkflowBuilder(name="parent.research", start_executor=intake, checkpoint_storage=storage)
    builder.add_edge(intake, idea)
    builder.add_edge(idea, research)
    return builder.build()


# --------------------------------------------------------------------------- run helpers
def summarize(result: Any) -> dict:
    kinds: dict[str, int] = {}
    for event in result:
        kinds[str(getattr(event, "type", "?"))] = kinds.get(str(getattr(event, "type", "?")), 0) + 1
    requests = []
    for event in result.get_request_info_events():
        data = getattr(event, "data", None)
        requests.append(
            {
                "request_id": getattr(data, "request_id", None) or getattr(event, "request_id", None),
                "response_type": str(getattr(data, "response_type", None)),
                "data": str(data)[:200],
            }
        )
    try:
        final_state = str(result.get_final_state())
    except Exception as exc:  # noqa: BLE001
        final_state = f"unknown: {exc}"
    return {
        "final_state": final_state,
        "outputs": result.get_outputs(),
        "requests": requests,
        "event_types": kinds,
    }


async def phase_pause(propagate: bool) -> dict:
    storage = FileCheckpointStorage(STATE_DIR / "checkpoints")
    workflow = build_parent(storage, propagate_request=propagate)
    result = await workflow.run("用多智能体做课程论文的复现实验")
    summary = summarize(result)
    summary["last_checkpoint_id"] = workflow.get_last_checkpoint_id()
    summary["propagate_request"] = propagate
    return summary


async def phase_resume() -> dict:
    gate = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    storage = FileCheckpointStorage(STATE_DIR / "checkpoints")
    workflow = build_parent(storage, propagate_request=bool(gate.get("propagate_request")))
    result = await workflow.run(
        checkpoint_id=gate["last_checkpoint_id"],
        responses={gate["request_id"]: True},
    )
    summary = summarize(result)
    summary["resumed_from"] = gate["last_checkpoint_id"]
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("phase", choices=["pause", "resume"])
    parser.add_argument("--propagate", action="store_true")
    args = parser.parse_args()

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    if args.phase == "pause":
        summary = asyncio.run(phase_pause(args.propagate))
        requests = summary.get("requests") or []
        checkpoint = summary.get("last_checkpoint_id")
        if checkpoint and requests:
            STATE_FILE.write_text(
                json.dumps(
                    {
                        "last_checkpoint_id": checkpoint,
                        "request_id": requests[0].get("request_id") or "gate.research",
                        "propagate_request": args.propagate,
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
    else:
        summary = asyncio.run(phase_resume())

    print(json.dumps(summary, ensure_ascii=False, indent=2, default=str)[:4000])


if __name__ == "__main__":
    main()
