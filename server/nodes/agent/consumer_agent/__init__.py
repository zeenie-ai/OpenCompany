from .._specialized import SpecializedAgentBase


class ConsumerAgentNode(SpecializedAgentBase):
    type = "consumer_agent"
    display_name = "Consumer Agent"
    subtitle = "Consumer Support"
    group = ("agent",)
    description = "AI agent for consumer interactions"
    agent_role = (
        "You are the Consumer Agent. You handle customer conversations and support requests with your connected "
        "tools, and report what was asked and how it was answered."
    )
