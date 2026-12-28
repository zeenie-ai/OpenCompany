"""What an agent is told about its own role, kept in one place.

``prepare_agent_payload`` (``services/temporal/agent_activities.py``) and
``AIService.execute_chat_agent`` (in-process) add these texts to the system
message they build for a turn. They are words for the model only: which
tools an agent holds, who may assign work to whom and how a task is reviewed
are decided by the agent-instance runtime (``services/agent_instances``),
which nothing here changes.

A specialized agent type has a role of its own (``agent_role`` on its node
class, e.g. the Browser AI Agent's ``BROWSER_AGENT_ROLE``).
``with_own_prompt`` puts it first in the system message whatever else was
composed: the saved System Message, a personality skill that replaced it, a
delegated task, team text. General agents (AI Agent, Zeenie), the AI Employee
(its team text is below), the Android agents (mobile-use brings its own role
prompts) and the CLI agents have none.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

#: An AI Employee hands its work to a teammate of one of these types.
TEAM_LEAD_TYPES = frozenset({"orchestrator_agent", "ai_employee"})

#: Agent types whose System Message is the role a person writes for them: a
#: plain AI Agent and an AI Employee. A new hire's member or an agent the Agent
#: Builder adds takes its responsibility there; any other type keeps the role
#: it brings, and is given no System Message.
WRITTEN_ROLE_TYPES = frozenset({"aiAgent", "ai_employee"})

#: A new agent's default System Message: a placeholder, not a role.
GENERIC_SYSTEM_MESSAGE = "You are a helpful assistant"

#: Where a teammate's result goes. A teammate cannot assign work, so it reads
#: this in place of the lead's paragraph about assigning it.
WORKER_PROMPT = (
    "Return your findings and evidence to the employee who assigned this task. "
    "Peer messages are for coordination. Only the owner can approve an action. "
    "If the work needs owner action, report the blocker, what remains unfinished, "
    "and what the owner needs to do."
)


def own_prompt(node_type: str | None, context: Mapping[str, Any] | None = None, *, hired: bool = False) -> str:
    """The role an agent type brings of its own, or ``""``.

    A member of a team hired with a team plan keeps the role its hire wrote
    for it (``services/employees/team_recipe.py`` gave every such member one),
    so it gets no class role on top. A hire built as the editor builds a team
    writes none for a specialized member, which keeps its type's own role.
    """
    if hired or not node_type:
        return ""
    from services.node_registry import get_node_class

    return str(getattr(get_node_class(str(node_type)), "agent_role", "") or "")


def with_own_prompt(own: str, composed: str) -> str:
    """``composed`` with the agent's own role first.

    Unchanged when it already starts with the role (a Browser AI Agent's
    saved System Message is its role). Otherwise one copy found further in is
    moved to the front, the bare placeholder ``GENERIC_SYSTEM_MESSAGE`` is
    dropped, and the rest follows after a blank line.
    """
    if not own or composed.startswith(own):
        return composed
    rest = composed.replace(own, "", 1).strip()
    if rest == GENERIC_SYSTEM_MESSAGE:
        rest = ""
    elif rest.startswith(GENERIC_SYSTEM_MESSAGE + "\n"):
        rest = rest[len(GENERIC_SYSTEM_MESSAGE):].lstrip("\n")
    return f"{own}\n\n{rest}" if rest else own

#: Said to a hired chat contact when it reviews its Orchestrator's submission.
REVIEW_FEEDBACK_NOTE = (
    "In review feedback, say what is missing in the owner's words; "
    "do not say which specialist should do the work."
)


def employee_handoff_prompt(team_leads: Iterable[tuple[str, str]], *, reply_first: bool = False) -> str:
    """How an AI Employee built in the editor works with the team lead wired
    beneath it: it hands every request over, waits for the reviewed result in
    the same turn, checks it and reports it.

    ``team_leads`` holds ``(label, spawn tool name)`` for each team-lead
    teammate. Without one there is nothing to hand work to and the text is
    empty, so an AI Employee with its specialists wired straight to it keeps
    the prompt it has today.

    With ``reply_first`` (a turn of a lead that answers first,
    ``agent_instances.protocol.replies_first``) it does not wait: it tells the
    owner what it started and ends the turn, and reviews and reports the work
    in the turn its review notice starts. That turn holds no wait_for_agents.
    """
    leads = [(str(label), str(tool)) for label, tool in team_leads]
    if not leads:
        return ""
    if len(leads) == 1:
        lead, tool = leads[0]
        opening = (f"Your team: {lead} runs it. {lead} gives each request to the right specialist, "
                   "has the work done and reviews it. You do not do the work yourself.")
        call = f"call {tool}(instructions)"
        judged = f"{lead} by the tools listed on {tool}"
        reporter = chooser = lead
        again = f"Call {tool} for each new request."
    else:
        names = ", ".join(f"{lead} ({tool})" for lead, tool in leads[:-1]) + f" and {leads[-1][0]} ({leads[-1][1]})"
        opening = (f"Your teams: {names} each run one; give each request to the one whose team fits it. "
                   "Each gives the request to the right specialist, has the work done and reviews it. "
                   "You do not do the work yourself.")
        call = "call that team lead's spawn tool with the instructions"
        judged = "a team lead by the tools listed on its spawn tool"
        reporter, chooser = "that team lead", "it"
        again = "Call the spawn tool again for each new request."
    if reply_first:
        result = (
            "- Then answer the owner in a sentence or two: what you have started, and that the result will follow "
            "here when it is ready. End your turn with that answer. Do not wait for the work and do not describe it "
            "as done: an assignment receipt is not a result.",
            "- The work comes back as a [task_review] input in a later turn. Read the task with get_task and compare "
            "it with the request: accept_task if it answers it, otherwise request_changes saying what is missing. "
            "If the task failed, use retry_task when another attempt can work.",
            "- Your answer in that turn is the next message the owner reads. After accept_task, give them the "
            "result, and say plainly what could not be done or verified, and why. After request_changes or "
            "retry_task nothing is sent: the owner hears from you when the work is back. If the work cannot be "
            "done, tell them what failed and why.",
        )
    else:
        result = (
            "- Then call wait_for_agents(agents=[its agent ID], timeout_seconds=300), again while it is pending, so this "
            "reply carries the result. When its task is submitted, read it with get_task and compare it with the request: "
            "accept_task if it answers it, otherwise request_changes saying what is missing.",
            "- Then give the owner the result, and say plainly what could not be done or verified, and why. "
            "An assignment receipt is not a result.",
        )
    return "\n".join((
        opening,
        "A [handoff] input is the new message or event that started this run. A [task_review] input is submitted work.",
        "- For every request that needs work (looking something up, live data such as weather or prices, browsing, "
        f"email, files, code, accounts), {call}. Do not judge {judged}: its team holds the tools. "
        f"Never answer such a request from memory, and never say you lack a tool before {reporter} has reported.",
        "- Write the instructions as the owner's request in their own words, with the details they gave and what a "
        f"complete answer must contain. Do not name a specialist or say who should do the work: {chooser} chooses.",
        *result,
        "- When the work stopped because an app is not connected, another attempt cannot work: accept_task, then tell the "
        "owner which app it is and what needed it. A card in this chat lets them connect it; explain the steps only if they "
        "ask. When they say to go on, hand the request over again. Anyone but the owner hears only that it can't be done "
        "right now.",
        f"- {again} Use assign_task only for an agent that list_agents shows is still open.",
        "- Answer greetings, thanks, questions about yourself and status questions yourself, without assigning work. "
        "For status, read list_tasks or get_task.",
    ))


def job_mission_note(plan: Mapping[str, Any] | None) -> str:
    """How a hired chat contact words the job it submits: the result the owner
    wants, in their words, never the specialist who should do it."""
    lead = "the Orchestrator" if (plan or {}).get("orchestrator_node_id") else "your team lead"
    return ("In submit_job, state the result the owner wants in their own words, with the details they gave. "
            f"Do not name a specialist, agent ID or node ID, and do not tell {lead} who should do the work: it chooses. "
            "If a result was wrong or incomplete, say what was wrong, not who should redo it.")
