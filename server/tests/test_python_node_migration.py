"""A saved graph that holds the retired ``montyExecutor`` node is rewritten to
``pythonExecutor`` wherever a graph is normalized."""

from __future__ import annotations

from services.workflow_migrations import normalize_legacy_python_nodes, normalize_workflow_graph


def _node(node_id: str, node_type: str):
    return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "data": {"label": node_id}}


def _tool_edge(source: str, target: str):
    return {"id": f"{source}-{target}", "source": source, "target": target, "sourceHandle": "output-tool", "targetHandle": "input-tools"}


def test_the_retired_node_becomes_a_python_executor_with_its_settings():
    saved = {"code": "1 + 1", "timeout": 5, "max_memory_mb": 64, "capabilities": ["workspace_read", "http_get"]}

    result = normalize_workflow_graph("7", [_node("sandbox", "montyExecutor")], [], {"sandbox": saved})

    assert [node["type"] for node in result.nodes] == ["pythonExecutor"]
    assert result.aliases == {"sandbox": "7:pythonExecutor:1"}
    assert result.node_parameters == {
        "7:pythonExecutor:1": {"code": "1 + 1", "timeout": 5, "max_memory_mb": 64, "capabilities": ["http_get"]}
    }
    assert result.warnings == []


def test_the_rewrite_is_idempotent():
    first = normalize_workflow_graph("7", [_node("sandbox", "montyExecutor")], [], {"sandbox": {"code": "1"}})
    second = normalize_workflow_graph("7", first.nodes, first.edges, first.node_parameters)

    assert second.nodes == first.nodes
    assert second.node_parameters == first.node_parameters
    assert second.aliases == {}


def test_its_edges_follow_the_new_id():
    nodes = [_node("agent", "aiAgent"), _node("sandbox", "montyExecutor")]

    result = normalize_workflow_graph("7", nodes, [_tool_edge("sandbox", "agent")])

    assert [(edge["source"], edge["target"]) for edge in result.edges] == [("7:pythonExecutor:1", "7:aiAgent:1")]


def test_an_agent_that_had_both_tools_keeps_its_python_executor():
    nodes = [_node("agent", "aiAgent"), _node("sandbox", "montyExecutor"), _node("python", "pythonExecutor")]
    edges = [_tool_edge("sandbox", "agent"), _tool_edge("python", "agent")]

    out_nodes, out_edges, _, warnings = normalize_legacy_python_nodes(nodes, edges)

    assert [node["type"] for node in out_nodes] == ["aiAgent", "pythonExecutor", "pythonExecutor"]
    assert [edge["source"] for edge in out_edges] == ["python"]
    assert warnings == ["sandbox: removed its tool connection to agent, which already has a Python tool"]


def test_a_graph_without_the_retired_node_is_left_alone():
    nodes = [_node("agent", "aiAgent"), _node("python", "pythonExecutor")]
    edges = [_tool_edge("python", "agent")]
    saved = {"python": {"code": "1", "capabilities": ["workspace_write"]}}

    out_nodes, out_edges, params, warnings = normalize_legacy_python_nodes(nodes, edges, saved)

    assert out_nodes == nodes
    assert out_edges == edges
    assert params == saved
    assert warnings == []
