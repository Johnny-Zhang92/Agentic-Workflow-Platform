"""Workflow Spec 的校验与图查询。"""

from __future__ import annotations

import pytest

from core.workflow_spec import EdgeSpec, NodeKind, NodeSpec, WorkflowSpec


def _node(node_id: str, kind: NodeKind = NodeKind.PLUGIN) -> NodeSpec:
    return NodeSpec(id=node_id, kind=kind, title=node_id)


def test_linear_spec_defaults_entry_and_is_serializable():
    spec = WorkflowSpec(
        id="wf.idea",
        name="Idea 流程",
        nodes=[_node("idea"), _node("review")],
        edges=[EdgeSpec(source="idea", target="review")],
    )
    assert spec.entry == "idea"
    assert spec.successors("idea") == ["review"]
    assert spec.predecessors("review") == ["idea"]
    assert spec.is_acyclic()

    graph = spec.to_graph_dict()
    assert [node["id"] for node in graph["nodes"]] == ["idea", "review"]
    assert graph["entry"] == "idea"


def test_fanout_fanin_shape_is_accepted():
    spec = WorkflowSpec(
        id="wf.fan",
        nodes=[_node("seed"), _node("a"), _node("b"), _node("c"), _node("merge", NodeKind.FANIN)],
        edges=[
            EdgeSpec(source="seed", target="a"),
            EdgeSpec(source="seed", target="b"),
            EdgeSpec(source="seed", target="c"),
            EdgeSpec(source="a", target="merge"),
            EdgeSpec(source="b", target="merge"),
            EdgeSpec(source="c", target="merge"),
        ],
    )
    assert spec.successors("seed") == ["a", "b", "c"]
    assert len(spec.predecessors("merge")) == 3
    assert spec.reachable_from("seed") == {"seed", "a", "b", "c", "merge"}


def test_duplicate_node_id_is_rejected():
    with pytest.raises(ValueError, match="重复"):
        WorkflowSpec(id="wf", nodes=[_node("x"), _node("x")], edges=[])


def test_edge_to_unknown_node_is_rejected():
    with pytest.raises(ValueError, match="不存在"):
        WorkflowSpec(
            id="wf",
            nodes=[_node("x")],
            edges=[EdgeSpec(source="x", target="ghost")],
        )


def test_unreachable_node_is_rejected():
    with pytest.raises(ValueError, match="不可达"):
        WorkflowSpec(
            id="wf",
            nodes=[_node("x"), _node("y"), _node("orphan")],
            edges=[EdgeSpec(source="x", target="y")],
        )


def test_cycle_is_rejected():
    # 入口 a 无入边，环在 b <-> c 之间，确保走到 DAG 检查而不是入口检查
    with pytest.raises(ValueError, match="DAG"):
        WorkflowSpec(
            id="wf",
            entry="a",
            nodes=[_node("a"), _node("b"), _node("c")],
            edges=[
                EdgeSpec(source="a", target="b"),
                EdgeSpec(source="b", target="c"),
                EdgeSpec(source="c", target="b"),
            ],
        )


def test_entry_with_incoming_edge_is_rejected():
    with pytest.raises(ValueError, match="入边"):
        WorkflowSpec(
            id="wf",
            entry="b",
            nodes=[_node("a"), _node("b")],
            edges=[EdgeSpec(source="a", target="b")],
        )


def test_self_loop_and_duplicate_edges_are_rejected():
    with pytest.raises(ValueError, match="自环"):
        WorkflowSpec(id="wf", nodes=[_node("a")], edges=[EdgeSpec(source="a", target="a")])

    with pytest.raises(ValueError, match="重复的边"):
        WorkflowSpec(
            id="wf",
            nodes=[_node("a"), _node("b")],
            edges=[EdgeSpec(source="a", target="b"), EdgeSpec(source="a", target="b")],
        )
