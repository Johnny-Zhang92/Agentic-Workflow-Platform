"""Phase 0 PoC-03: map MAF WorkflowEvents onto ARP product events.

Goal: prove the UI can be driven by *product* events only (stage / node / gate /
artifact), without binding the frontend to MAF's event schema.

The mapper here is the prototype of `core/maf_events.py`.

Run:
    python scripts/poc/maf_event_mapping_poc.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_framework import FileCheckpointStorage  # noqa: E402

from maf_two_layer_poc import build_parent  # noqa: E402

STATE = Path("/tmp/maf-poc-events")


def _field(obj: Any, *names: str) -> Any:
    for name in names:
        value = getattr(obj, name, None)
        if value is not None:
            return value
        if isinstance(obj, dict) and obj.get(name) is not None:
            return obj[name]
    return None


class ProductEventMapper:
    """MAF WorkflowEvent -> 产品事件。

    产品事件只保留科研语义需要的字段：节点、阶段、状态、门禁、产物。
    """

    #: 框架事件类型 -> 产品事件类型
    KIND_MAP = {
        "started": "run.started",
        "status": "run.status",
        "superstep_started": "phase.started",
        "superstep_completed": "phase.completed",
        "executor_invoked": "node.started",
        "executor_completed": "node.completed",
        "executor_failed": "node.failed",
        "output": "artifact.emitted",
        "intermediate": "artifact.intermediate",
        "request_info": "approval.required",
        "failed": "run.failed",
    }

    def map(self, event: Any) -> dict[str, Any] | None:
        kind = str(getattr(event, "type", "") or "")
        product = self.KIND_MAP.get(kind)
        if product is None:
            return None
        node_id = _field(event.data, "executor_id", "id") or _field(event, "executor_id", "source_id")
        payload: dict[str, Any] = {"node_id": node_id or ""}
        if kind == "request_info":
            payload["request_id"] = _field(event.data, "request_id") or _field(event, "request_id")
            payload["response_type"] = str(_field(event.data, "response_type"))
            payload["prompt"] = str(_field(event.data, "data") or _field(event, "data"))[:160]
        elif kind in {"output", "intermediate"}:
            payload["preview"] = str(_field(event, "data"))[:160]
        elif kind == "status":
            payload["state"] = str(_field(event, "state"))
        return {"type": product, "node_id": node_id or "", "payload": payload}


async def run_once() -> tuple[list[Any], list[dict[str, Any]], str]:
    storage = FileCheckpointStorage(STATE / "checkpoints")
    workflow = build_parent(storage, propagate_request=True)
    result = await workflow.run("用多智能体做课程论文的复现实验")

    mapper = ProductEventMapper()
    mapped = [item for item in (mapper.map(event) for event in result) if item]
    return list(result), mapped, workflow.get_last_checkpoint_id() or ""


def main() -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    raw, mapped, checkpoint = asyncio.run(run_once())

    print("=== raw MAF event types ===")
    seen: dict[str, int] = {}
    for event in raw:
        seen[str(getattr(event, "type", "?"))] = seen.get(str(getattr(event, "type", "?")), 0) + 1
    print(json.dumps(seen, ensure_ascii=False))

    print("\n=== one raw sample per type ===")
    printed: set[str] = set()
    for event in raw:
        kind = str(getattr(event, "type", "?"))
        if kind in printed:
            continue
        printed.add(kind)
        print(kind, "->", str(vars(event) if hasattr(event, "__dict__") else event)[:260])

    print("\n=== product event stream ===")
    for item in mapped:
        print(f"  {item['type']:<20} {item['node_id']:<22} {json.dumps(item['payload'], ensure_ascii=False)[:120]}")

    print("\n=== coverage ===")
    node_ids = {item["node_id"] for item in mapped if item["type"] == "node.started"}
    gates = [item for item in mapped if item["type"] == "approval.required"]
    artifacts = [item for item in mapped if item["type"].startswith("artifact.")]
    print("nodes seen:", sorted(node_ids))
    print("gate events:", len(gates), "artifact events:", len(artifacts), "checkpoint:", checkpoint)


if __name__ == "__main__":
    main()
