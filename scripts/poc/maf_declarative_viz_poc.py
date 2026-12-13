"""Phase 0 PoC-05: declarative YAML, graph export and visualization.

Three questions:
1. Can a MAF workflow be serialized to a graph description the UI can render?
2. Can MAF's declarative YAML produce an executable workflow (no hand-written graph)?
3. What does the declarative dialect require at runtime (expressions, state, branches)?

Run:
    python scripts/poc/maf_declarative_viz_poc.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import agent_framework as af  # noqa: E402

from maf_two_layer_poc import build_plugin_idea  # noqa: E402

# 只用字面量：不触发 PowerFx 表达式求值
YAML_LITERAL = """
kind: Workflow
trigger:
  kind: OnConversationStart
  id: idea_brief_workflow
  actions:
    - kind: SetVariable
      id: set_idea
      variable: Local.Idea
      value: "多智能体并行做课程论文复现"
    - kind: SendActivity
      id: emit_note
      activity: "idea brief ready"
"""

# 引用变量：需要 PowerFx 表达式求值
YAML_EXPRESSION = """
kind: Workflow
trigger:
  kind: OnConversationStart
  id: idea_brief_workflow
  actions:
    - kind: SetVariable
      id: set_idea
      variable: Local.Idea
      value: "多智能体并行做课程论文复现"
    - kind: SendActivity
      id: emit_note
      activity: =Local.Idea
"""

# 条件分支：condition 通常是表达式
YAML_BRANCH = """
kind: Workflow
trigger:
  kind: OnConversationStart
  id: gate_workflow
  actions:
    - kind: SetVariable
      id: set_flag
      variable: Local.Approved
      value: "yes"
    - kind: If
      id: check_flag
      condition: =Local.Approved == "yes"
      actions:
        - kind: SendActivity
          id: yes_branch
          activity: "approved"
      elseActions:
        - kind: SendActivity
          id: no_branch
          activity: "rejected"
"""


def summarize_graph(workflow: af.Workflow) -> dict:
    data = workflow.to_dict()
    executors = data.get("executors") or {}
    groups = data.get("edge_groups") or []
    edges: list[tuple[str, str]] = []
    for group in groups:
        for edge in group.get("edges") or []:
            source = str(edge.get("source_id", ""))
            target = str(edge.get("target_id", ""))
            if not source.startswith("internal:") and not target.startswith("internal:"):
                edges.append((source, target))
    return {
        "name": data.get("name"),
        "start": data.get("start_executor_id"),
        "executors": list(executors.keys()) if isinstance(executors, dict) else executors,
        "edge_groups": [group.get("type") for group in groups],
        "edges": edges,
        "mermaid": af.WorkflowViz(workflow).to_mermaid(),
    }


async def run_yaml(yaml_text: str, label: str) -> dict:
    from agent_framework_declarative import WorkflowFactory

    factory = WorkflowFactory()
    workflow = factory.create_workflow_from_yaml(yaml_text)
    graph = summarize_graph(workflow)
    try:
        result = await workflow.run("start")
        return {
            "label": label,
            "executors": graph["executors"],
            "edge_types": sorted(set(graph["edge_groups"])),
            "outputs": result.get_outputs(),
            "final_state": str(result.get_final_state()),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "label": label,
            "executors": graph["executors"],
            "edge_types": sorted(set(graph["edge_groups"])),
            "error": f"{type(exc).__name__}: {str(exc)[:200]}",
        }


def main() -> None:
    print("=== 1) graph export (hand-built plugin workflow) ===")
    graph = summarize_graph(build_plugin_idea())
    print("name:", graph["name"], "start:", graph["start"])
    print("executors:", graph["executors"])
    print("edge groups:", sorted(set(graph["edge_groups"])))
    print("edges:", graph["edges"])
    print("mermaid:\n" + graph["mermaid"])

    for label, yaml_text in (
        ("literal", YAML_LITERAL),
        ("expression", YAML_EXPRESSION),
        ("branch", YAML_BRANCH),
    ):
        print(f"\n=== declarative: {label} ===")
        print(json.dumps(asyncio.run(run_yaml(yaml_text, label)), ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
