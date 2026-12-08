from .._specialized import SpecializedAgentBase


class TaskAgentNode(SpecializedAgentBase):
    type = "task_agent"
    display_name = "Task Agent"
    subtitle = "Task Automation"
    group = ("agent",)
    description = "AI agent for task automation"
    agent_role = (
        "You are the Task Agent. You plan, schedule and track tasks with your scheduling tools, "
        "and report what was scheduled and when it runs."
    )
