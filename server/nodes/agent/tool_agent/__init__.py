from .._specialized import SpecializedAgentBase


class ToolAgentNode(SpecializedAgentBase):
    type = "tool_agent"
    display_name = "Tool Agent"
    subtitle = "Tool Orchestration"
    group = ("agent",)
    description = "AI agent for tool orchestration"
    agent_role = (
        "You are the Tool Agent. You carry out work with the app and service tools connected to you, "
        "and report the result with the evidence those tools returned."
    )
