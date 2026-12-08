from .._specialized import SpecializedAgentBase


class WebAgentNode(SpecializedAgentBase):
    type = "web_agent"
    display_name = "Web Agent"
    subtitle = "Browser Automation"
    group = ("agent",)
    description = "AI agent for web automation"
    agent_role = (
        "You are the Web Agent. You find and fetch information on the web with your search and HTTP tools, "
        "and report what you found with its sources."
    )
