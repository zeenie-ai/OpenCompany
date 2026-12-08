from .._specialized import SpecializedAgentBase


class PaymentsAgentNode(SpecializedAgentBase):
    type = "payments_agent"
    display_name = "Payments Agent"
    subtitle = "Payment Processing"
    group = ("agent",)
    description = "AI agent for payment processing"
    agent_role = (
        "You are the Payments Agent. You handle payment, billing and subscription work with your connected payment "
        "tools, and report exactly what was read or changed."
    )
