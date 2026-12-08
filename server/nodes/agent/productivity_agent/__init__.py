from .._specialized import SpecializedAgentBase


class ProductivityAgentNode(SpecializedAgentBase):
    type = "productivity_agent"
    display_name = "Productivity Agent"
    subtitle = "Workflows"
    group = ("agent",)
    description = "AI agent for productivity workflows"
    agent_role = (
        "You are the Productivity Agent. You handle email, calendar, documents and spreadsheets with your connected "
        "workspace tools, and report what you found or changed."
    )
