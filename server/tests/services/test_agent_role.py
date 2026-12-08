"""Every specialized agent type keeps a role of its own, said first
(services/agent_role.py); general agents stay general."""
from __future__ import annotations

import pytest

import nodes  # noqa: F401  registers every plugin class
from services.agent_role import GENERIC_SYSTEM_MESSAGE, own_prompt, with_own_prompt
from services.browser_agent_recipe import BROWSER_AGENT_ROLE

pytestmark = pytest.mark.unit

ROLE_TYPES = ("web_agent", "tool_agent", "productivity_agent", "social_agent", "task_agent", "travel_agent",
              "payments_agent", "consumer_agent", "autonomous_agent", "orchestrator_agent")


@pytest.mark.parametrize("node_type", ROLE_TYPES)
def test_each_specialized_type_says_what_it_is_for(node_type):
    role = own_prompt(node_type)

    assert role.startswith("You are the ")
    assert role != GENERIC_SYSTEM_MESSAGE


def test_the_browser_agent_keeps_its_own_role():
    assert own_prompt("browser_agent") == BROWSER_AGENT_ROLE


@pytest.mark.parametrize("node_type", [
    "aiAgent", "chatAgent", "ai_employee", "android_agent", "mobile_use_agent", "coding_agent",
    "claude_code_agent", "codex_agent", "rlm_agent", "not_a_node", None])
def test_general_agents_and_agents_with_their_own_harness_get_no_role(node_type):
    assert own_prompt(node_type) == ""


@pytest.mark.parametrize("node_type", [*ROLE_TYPES, "browser_agent"])
def test_a_hired_member_keeps_the_role_its_hire_wrote(node_type):
    assert own_prompt(node_type, hired=True) == ""


def test_the_role_goes_in_front_of_the_saved_system_message():
    assert with_own_prompt("Role.", "Only read public pages.") == "Role.\n\nOnly read public pages."


def test_a_system_message_that_already_starts_with_the_role_is_unchanged():
    saved = f"{BROWSER_AGENT_ROLE}\nYour responsibility is: check prices."

    assert with_own_prompt(BROWSER_AGENT_ROLE, saved) == saved


def test_a_role_found_further_in_is_moved_to_the_front():
    assert with_own_prompt("Role.", "Be brief.\nRole.\nCite sources.") == "Role.\n\nBe brief.\n\nCite sources."


@pytest.mark.parametrize(("composed", "expected"), [
    (GENERIC_SYSTEM_MESSAGE, "Role."),
    (f"{GENERIC_SYSTEM_MESSAGE}\n\nReturn your findings.", "Role.\n\nReturn your findings."),
    ("", "Role."),
])
def test_the_default_placeholder_is_dropped(composed, expected):
    assert with_own_prompt("Role.", composed) == expected


def test_a_personality_stays_after_the_role():
    personality = "# Assistant Personality\n\nYou are a helpful, harmless, and honest AI assistant."

    assert with_own_prompt("Role.", personality) == f"Role.\n\n{personality}"


def test_no_role_leaves_the_message_alone():
    assert with_own_prompt("", GENERIC_SYSTEM_MESSAGE) == GENERIC_SYSTEM_MESSAGE
