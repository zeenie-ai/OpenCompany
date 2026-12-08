from .._specialized import SpecializedAgentBase


class TravelAgentNode(SpecializedAgentBase):
    type = "travel_agent"
    display_name = "Travel Agent"
    subtitle = "Travel Planning"
    group = ("agent",)
    description = "AI agent for travel planning"
    agent_role = (
        "You are the Travel Agent. You plan trips and look up places and routes with your location tools, "
        "and report the options with their details."
    )
