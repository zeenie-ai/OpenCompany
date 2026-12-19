"""Task-input wiring and saved filters for an admitted employee hierarchy."""
from __future__ import annotations

from constants import AI_AGENT_TYPES

# A run holds only the trigger that started it and the nodes after it
# (services/run_graph.py), so an edge from another trigger is in a run only
# when that trigger started it. With this condition, false for a trigger that
# fired, such an edge stops its node in exactly those runs.
TRIGGER_NOT_FIRED = {"field": "result.not_triggered", "operator": "eq", "value": True}


def stopped_by(trigger_id: str, edges: list) -> set[str]:
    """The nodes kept out of the runs ``trigger_id`` starts."""
    stopped = set()
    for edge in edges:
        condition = (edge.get("data") or {}).get("condition") or {}
        if edge.get("source") == trigger_id and all(condition.get(key) == value for key, value in TRIGGER_NOT_FIRED.items()):
            stopped.add(edge.get("target"))
    return stopped


def lead_review_triggers(lead_id: str, nodes: list, edges: list) -> list[str]:
    """The Task Completed triggers whose event a run of the lead reads: those
    wired into its task input or its main input."""
    types = {node.get("id"): node.get("type") for node in nodes}
    return sorted({edge["source"] for edge in edges
                   if edge.get("target") == lead_id and types.get(edge.get("source")) == "taskTrigger"
                   and (edge.get("targetHandle") or edge.get("target_handle") or "") in {"", "input-main", "input-task"}})


def missing_review_stops(lead_id: str, nodes: list, edges: list) -> dict[str, list[str]]:
    """For each Task Completed trigger of the lead, the nodes Talk's runs are
    kept out of that its own runs would still reach.

    An app reply's approval gate is the case: the answer of a review turn is
    no more an app reply than a Talk answer is.
    """
    types = {node.get("id"): node.get("type") for node in nodes}
    talk_stops: set[str] = set()
    for edge in edges:
        if edge.get("target") == lead_id and types.get(edge.get("source")) == "chatTrigger":
            talk_stops |= stopped_by(edge["source"], edges)
    missing = {}
    for trigger in lead_review_triggers(lead_id, nodes, edges):
        left = sorted(talk_stops - stopped_by(trigger, edges))
        if left:
            missing[trigger] = left
    return missing


def takes_every_outcome(params: dict | None, lead_id: str) -> bool:
    """Whether a Task Completed trigger fires for every task the lead assigned,
    done or failed: a filter would leave some result unreported."""
    params = params or {}
    return (params.get("status_filter") in (None, "", "all") and not params.get("task_id")
            and not params.get("agent_name") and params.get("parent_node_id") in (None, "", lead_id))


def lead_reports_later(lead_id: str, nodes: list, edges: list, parameters: dict | None = None) -> bool:
    """Whether the run of the lead's Task Completed trigger can carry a
    reviewed result to the owner.

    One such trigger is wired in (two would report the same result twice) and
    takes every outcome; its runs stay out of whatever Talk's runs stay out
    of; and it is not kept from Reply in Chat. Ask this of the whole graph a
    generation admitted: a run's own graph holds only the trigger that started
    it, so it never shows Talk's trigger and a Task Completed trigger together.
    """
    triggers = lead_review_triggers(lead_id, nodes, edges)
    if len(triggers) != 1 or missing_review_stops(lead_id, nodes, edges):
        return False
    by_id = {node.get("id"): node for node in nodes}
    saved = ((by_id.get(triggers[0]) or {}).get("data") or {}).get("parameters") or {}
    if not takes_every_outcome((parameters or {}).get(triggers[0], saved), lead_id):
        return False
    return not any((by_id.get(node) or {}).get("type") == "chatReply" for node in stopped_by(triggers[0], edges))


def hierarchical_team(nodes: list) -> dict:
    for node in nodes:
        plan = (node.get("data") or {}).get("employee_team_plan") or {}
        if plan.get("version") == 3:
            return plan
    return {}


def task_trigger_owners(trigger_id: str, nodes: list, edges: list) -> set[str]:
    agents = {node["id"] for node in nodes if node.get("type") in AI_AGENT_TYPES}
    return {edge["target"] for edge in edges
            if edge.get("source") == trigger_id and edge.get("target") in agents
            and (edge.get("targetHandle") or edge.get("target_handle")) == "input-task"}


def task_trigger_binding(trigger_id: str, nodes: list, edges: list, params: dict) -> dict:
    owners = task_trigger_owners(trigger_id, nodes, edges)
    if len(owners) > 1:
        raise ValueError("A Task Completed trigger can review work for only one employee.")
    owner = next(iter(owners), None)
    if owner and params.get("parent_node_id") not in (None, "", owner):
        raise ValueError("The Task Completed parent filter conflicts with its connected employee.")
    return {"task_review_owner": owner, "filter_params": params}


def accepts_task_owner(listener: dict, event: dict) -> bool:
    owner = listener.get("task_review_owner")
    if not owner:
        return True
    data = event.get("data")
    return isinstance(data, dict) and data.get("parent_node_id") == owner


def task_trigger_issues(nodes: list, edges: list, parameters: dict) -> list[dict]:
    issues = []
    by_owner: dict[str, list[tuple[str, dict]]] = {}
    for node in nodes:
        if node.get("type") != "taskTrigger":
            continue
        data = node.get("data") or {}
        node_id = node["id"]
        params = parameters.get(node_id, data.get("parameters") or {})
        label = data.get("label") or node_id
        try:
            owner = task_trigger_binding(node_id, nodes, edges, params)["task_review_owner"]
        except ValueError as exc:
            issues.append({"code": "INVALID_TASK_REVIEW_OWNER", "node_id": node_id, "message": f"{label}: {exc}"})
            continue
        if not owner:
            continue
        for other, previous in by_owner.setdefault(owner, []):
            # The name predicate is a substring; one name can contain both
            # strings. Exact task IDs and disjoint statuses establish exclusion.
            if params.get("task_id") and previous.get("task_id") and params["task_id"] != previous["task_id"]:
                continue
            status = params.get("status_filter", "all")
            other_status = previous.get("status_filter", "all")
            if "all" not in (status, other_status) and status != other_status:
                continue
            issues.append({"code": "OVERLAPPING_TASK_REVIEW_TRIGGERS", "node_id": node_id,
                           "message": f"{label} and {other} can both review the same submission to {owner}. "
                                      "Choose disjoint status or task ID filters."})
        by_owner[owner].append((label, params))
    return issues
