"""What the Browser tool is for: work that needs a real browser, never looking
things up or fetching data from public web pages. Sites block automated
browsers, and a page read this way costs many tokens.

The rule is the tool's own. An agent reads it in the tool's description and in
the shipped browser skill, and a lead reads it in its teammate roster. No
agent's System Message carries it.
"""
from __future__ import annotations

import pytest

import nodes  # noqa: F401  registers every plugin class
from nodes.browser.browser import BrowserNode
from services.plugin.edge_walker import _clip, describe_teammate_capabilities
from services.skill_defaults import v1_default
from services.skill_loader import get_skill_loader

pytestmark = pytest.mark.unit

NOT_FOR_DATA = "fetch data from public web pages"
INSTEAD = "search or HTTP tool"
ROSTER = "Not for research or fetching web data"


def test_the_tool_description_says_what_the_browser_is_not_for():
    assert NOT_FOR_DATA in BrowserNode.tool_description
    assert INSTEAD in BrowserNode.tool_description


def test_a_lead_reads_it_in_its_teammate_roster():
    """A roster shows 160 characters of each tool and skill; both keep the rule."""
    skill = get_skill_loader().load_skill("browser-skill")

    line = describe_teammate_capabilities(
        [{"label": "Browser", "node_type": "browser"}],
        [{"skill_name": "browser-skill", "description": _clip(skill.metadata.description)}])

    assert line.count(ROSTER) == 2


@pytest.mark.parametrize("variant", ["legacy", "v1"])
def test_both_shipped_skill_bodies_say_it(variant):
    skill = get_skill_loader().load_skill("browser-skill")
    body = skill.instructions if variant == "legacy" else v1_default("browser-skill", skill).instructions

    assert NOT_FOR_DATA in body
    assert INSTEAD in body
