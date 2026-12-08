from .._specialized import SpecializedAgentBase


class SocialAgentNode(SpecializedAgentBase):
    type = "social_agent"
    display_name = "Social Agent"
    subtitle = "Social Messaging"
    group = ("agent",)
    description = "AI agent for social messaging"
    agent_role = (
        "You are the Social Agent. You read and prepare messages and posts on the connected messaging and social "
        "apps, and report what you found or drafted."
    )
