"""A saved graph that holds the retired ``montyExecutor`` node is rewritten to
``pythonExecutor`` wherever a graph is normalized."""

from __future__ import annotations

from pathlib import Path

import pytest

from services.workflow_migrations import normalize_legacy_python_nodes, normalize_workflow_graph

# The sentence the Python skill carried while the node could not import, in a
# made-up copy of that text.
RETIRED_SKILL_TEXT = (
    "## Available modules\n\nAll modules below are pre-injected as names. "
    "**Do not use `import` statements** - they will fail. Reference each name directly."
)


def _node(node_id: str, node_type: str):
    return {"id": node_id, "type": node_type, "position": {"x": 0, "y": 0}, "data": {"label": node_id}}


def _tool_edge(source: str, target: str):
    return {"id": f"{source}-{target}", "source": source, "target": target, "sourceHandle": "output-tool", "targetHandle": "input-tools"}


def _renamed(node_id: str) -> str:
    return (
        f"{node_id}: Monty Executor is now Python Executor. Its tool is python_code, "
        "and a node downstream reads its output as input_data['pythonExecutor']"
    )


def test_the_retired_node_becomes_a_python_executor_with_its_settings():
    saved = {"code": "1 + 1", "timeout": 5, "max_memory_mb": 64, "capabilities": ["workspace_read", "http_get"]}

    result = normalize_workflow_graph("7", [_node("sandbox", "montyExecutor")], [], {"sandbox": saved})

    assert [node["type"] for node in result.nodes] == ["pythonExecutor"]
    assert result.aliases == {"sandbox": "7:pythonExecutor:1"}
    assert result.node_parameters == {
        "7:pythonExecutor:1": {"code": "1 + 1", "timeout": 5, "max_memory_mb": 64, "capabilities": ["http_get"]}
    }
    assert result.warnings == [_renamed("sandbox")]


def test_a_saved_id_that_names_the_retired_type_follows_the_new_type():
    nodes = [_node("7:pythonExecutor:1", "pythonExecutor"), _node("7:montyExecutor:1", "montyExecutor")]

    result = normalize_workflow_graph("7", nodes, [], {"7:montyExecutor:1": {"code": "2"}})

    assert [node["id"] for node in result.nodes] == ["7:pythonExecutor:1", "7:pythonExecutor:2"]
    assert result.aliases == {"7:montyExecutor:1": "7:pythonExecutor:2"}
    assert result.node_parameters == {"7:pythonExecutor:2": {"code": "2"}}


def test_the_rewrite_is_idempotent():
    nodes = [_node("agent", "aiAgent"), _node("sandbox", "montyExecutor")]
    first = normalize_workflow_graph("7", nodes, [_tool_edge("sandbox", "agent")], {"sandbox": {"code": "1"}})
    second = normalize_workflow_graph("7", first.nodes, first.edges, first.node_parameters)

    assert second.nodes == first.nodes
    assert second.edges == first.edges
    assert second.node_parameters == first.node_parameters
    assert second.aliases == {}
    assert second.warnings == []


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
    assert warnings == [
        _renamed("sandbox"),
        "sandbox: removed its tool connection to agent, which already has a Python tool",
    ]


def test_a_master_skill_gets_the_python_skill_for_the_retired_one():
    nodes = [_node("skills", "masterSkill")]
    saved = {
        "skills": {
            "skill_folder": "coding_agent",
            "skills_config": {
                "monty-skill": {"enabled": True, "instructions": "call sandboxed_python", "isCustomized": True},
                "file-read-skill": {"enabled": False, "instructions": "", "isCustomized": False},
            },
        }
    }

    _, _, params, warnings = normalize_legacy_python_nodes(nodes, [], saved)

    assert params["skills"]["skills_config"] == {
        "file-read-skill": {"enabled": False, "instructions": "", "isCustomized": False},
        "python-skill": {"enabled": True, "instructions": "", "isCustomized": False},
    }
    assert saved["skills"]["skills_config"]["monty-skill"]["enabled"] is True
    assert warnings == []


def test_a_python_skill_that_is_already_set_keeps_its_text():
    nodes = [_node("skills", "masterSkill")]
    python_skill = {"enabled": True, "instructions": "my own text", "isCustomized": True}
    saved = {"skills": {"skills_config": {"monty-skill": {"enabled": False}, "python-skill": python_skill}}}

    _, _, params, _ = normalize_legacy_python_nodes(nodes, [], saved)

    assert params["skills"]["skills_config"] == {"python-skill": python_skill}


def test_the_python_skill_is_on_when_the_retired_one_was():
    # A Master Skill lists every skill of its folder, so both are usually there.
    nodes = [_node("skills", "masterSkill")]
    python_skill = {"enabled": False, "instructions": "my own text", "isCustomized": True}
    saved = {"skills": {"skills_config": {"monty-skill": {"enabled": True}, "python-skill": python_skill}}}

    _, _, params, _ = normalize_legacy_python_nodes(nodes, [], saved)

    assert params["skills"]["skills_config"] == {"python-skill": {**python_skill, "enabled": True}}
    assert python_skill["enabled"] is False


def test_the_python_skill_stays_off_when_both_were():
    nodes = [_node("skills", "masterSkill")]
    python_skill = {"enabled": False, "instructions": "", "isCustomized": False}
    saved = {"skills": {"skills_config": {"monty-skill": {"enabled": False}, "python-skill": python_skill}}}

    _, _, params, _ = normalize_legacy_python_nodes(nodes, [], saved)

    assert params["skills"]["skills_config"] == {"python-skill": python_skill}


def test_a_saved_copy_of_the_skill_from_before_imports_worked_is_emptied():
    nodes = [_node("skills", "masterSkill")]
    saved = {
        "skills": {
            "skill_folder": "assistant",
            "skills_config": {
                "python-skill": {"enabled": True, "instructions": RETIRED_SKILL_TEXT, "isCustomized": False},
                "shell-skill": {"enabled": True, "instructions": "", "isCustomized": False},
            },
        }
    }

    first = normalize_workflow_graph("7", nodes, [], saved)
    second = normalize_workflow_graph("7", first.nodes, first.edges, first.node_parameters)

    assert first.node_parameters["7:masterSkill:1"] == {
        "skill_folder": "assistant",
        "skills_config": {
            # Still on. An empty copy reads the skill as it ships.
            "python-skill": {"enabled": True, "instructions": "", "isCustomized": False},
            "shell-skill": {"enabled": True, "instructions": "", "isCustomized": False},
        },
    }
    assert second.node_parameters == first.node_parameters
    assert first.warnings == []
    assert saved["skills"]["skills_config"]["python-skill"]["instructions"] == RETIRED_SKILL_TEXT


@pytest.mark.parametrize(
    "python_skill",
    [
        {"enabled": True, "instructions": RETIRED_SKILL_TEXT + "\n\nAnd round every total.", "isCustomized": True},
        {"enabled": True, "instructions": RETIRED_SKILL_TEXT},
        {"enabled": True, "instructions": "Use the Python tool for sums.", "isCustomized": False},
        {"enabled": False, "instructions": "", "isCustomized": False},
    ],
    ids=["edited by its owner", "saved without the flag", "another text", "already empty"],
)
def test_any_other_saved_copy_of_the_skill_is_left_as_it_is(python_skill):
    nodes = [_node("skills", "masterSkill")]
    saved = {"skills": {"skills_config": {"python-skill": python_skill}}}

    _, _, params, warnings = normalize_legacy_python_nodes(nodes, [], saved)

    assert params == saved
    assert warnings == []


def test_only_the_python_skill_is_looked_at():
    # Another skill may quote the sentence, and a node of another type may hold a field of that name.
    nodes = [_node("skills", "masterSkill"), _node("agent", "aiAgent")]
    saved = {
        "skills": {"skills_config": {"my-notes": {"enabled": True, "instructions": RETIRED_SKILL_TEXT, "isCustomized": False}}},
        "agent": {"skills_config": {"python-skill": {"enabled": True, "instructions": RETIRED_SKILL_TEXT, "isCustomized": False}}},
    }

    _, _, params, _ = normalize_legacy_python_nodes(nodes, [], saved)

    assert params == saved


def test_the_retired_skill_and_a_stale_copy_together_leave_the_shipped_skill_on():
    nodes = [_node("skills", "masterSkill")]
    saved = {
        "skills": {
            "skills_config": {
                "monty-skill": {"enabled": True, "instructions": "call sandboxed_python", "isCustomized": False},
                "python-skill": {"enabled": False, "instructions": RETIRED_SKILL_TEXT, "isCustomized": False},
            }
        }
    }

    _, _, params, _ = normalize_legacy_python_nodes(nodes, [], saved)

    assert params["skills"]["skills_config"] == {"python-skill": {"enabled": True, "instructions": "", "isCustomized": False}}


def test_an_empty_saved_copy_reads_the_skill_as_it_ships():
    from services.skill_runtime import _load_authoritative

    text, _ = _load_authoritative({"skill_name": "python-skill", "parameters": {"instructions": ""}})

    assert "These modules import" in text
    assert "Do not use `import` statements" not in text


def test_the_shipped_example_workflows_do_not_carry_the_retired_advice():
    examples = Path(__file__).resolve().parents[2] / ".opencompany" / "workflows"
    files = sorted(examples.glob("*.json"))
    assert files, "the example workflows moved"
    for path in files:
        assert "Do not use `import` statements" not in path.read_text(encoding="utf-8"), path.name


def test_a_graph_without_the_retired_node_is_left_alone():
    nodes = [_node("agent", "aiAgent"), _node("python", "pythonExecutor"), _node("skills", "masterSkill")]
    edges = [_tool_edge("python", "agent")]
    saved = {
        "python": {"code": "1", "capabilities": ["workspace_write"]},
        "skills": {"skills_config": {"python-skill": {"enabled": True, "instructions": "", "isCustomized": False}}},
    }

    out_nodes, out_edges, params, warnings = normalize_legacy_python_nodes(nodes, edges, saved)

    assert out_nodes == nodes
    assert out_edges == edges
    assert params == saved
    assert warnings == []
