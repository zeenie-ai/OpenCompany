"""Versioned employee recipe derived from the shipped AI Employee template.

Selection is deterministic and never accepts a node identifier, credential,
or tool catalogue from job text. The live plugin registry and Hire policy
decide which registered specialist may be instantiated.
"""

from __future__ import annotations

import re
from copy import deepcopy
from dataclasses import dataclass
from typing import Any, Iterable

from services.employees.apps import AppSpec, resolve_app
from services.employees.hire_request import HireTeamMember
from services.graph_build import (
    CONTEXT_TYPE, Edge, GraphAdditions, Labels, NewNode, NodeIds, add_to_graph, context_data, context_edge,
    graph_node, label_key, main_edge, ref, skill_edge, tool_edge,
)
from services.task_trigger_routing import TRIGGER_NOT_FIRED


@dataclass(frozen=True)
class Responsibility:
    key: str
    node_type: str
    label: str
    description: str
    words: tuple[str, ...]


OPERATIONS = Responsibility("operations", "tool_agent", "App tasks", "Handles routine work in your apps", ("email", "inbox", "gmail", "outlook", "message", "customer", "reception", "payment", "spreadsheet", "whatsapp", "telegram"))
# A role no specialty matches, such as a custom one, is a general AI Agent: its
# own instructions say what it does, and it takes the hire's web search when no
# research specialist does. It has no words, so job text never selects it.
GENERAL = Responsibility("general", "aiAgent", "General tasks", "Handles work no specialist covers", ())
RESPONSIBILITIES = (
    Responsibility("research", "web_agent", "Research", "Researches information", ("research", "search", "news", "brief", "web", "browser", "website", "competitor", "investigat")),
    Responsibility("calendar", "productivity_agent", "Appointments", "Checks your calendar and appointments", ("calendar", "appointment", "meeting", "book", "schedule")),
    Responsibility("coding", "coding_agent", "Development", "Builds and checks software", ("code", "coding", "software", "develop", "program", "github")),
    Responsibility("social", "social_agent", "Content", "Prepares content for your channels", ("social", "post", "content", "marketing", "instagram", "linkedin", "twitter")),
    OPERATIONS,
    GENERAL,
)
DEFAULT_RESPONSIBILITY = GENERAL
BROWSER = Responsibility("browser", "browser_agent", "Browser Agent", "Uses the web browser for assigned tasks",
                         ("browser", "web", "website", "research"))
_BROWSER_NAMES = {"browser", "web browser", "browser agent", "browser ai agent", "browser specialist"}

# A website can be either a research source or the requested deliverable.
# Match construction of an artifact within one clause of the reviewed brief.
_WEB_ARTIFACT = r"(?:web[ -]?sites?|sites?|web[ -]?apps?|web applications?|dashboards?|landing pages?)"
_BUILD_WEB_ARTIFACT = re.compile(
    rf"\b(?:build|create|implement|redesign|develop|make)\b"
    rf"(?:[ \t]+(?!(?:on|from|for|about|using|with|of|and|to)\b)[\w-]+){{0,8}}[ \t]+{_WEB_ARTIFACT}\b"
    rf"|\b{_WEB_ARTIFACT}[ \t]+(?:builder|developer)\b",
    re.IGNORECASE,
)


def select_responsibilities(job: str, apps: Iterable[str] = (), *,
                            default: Responsibility | None = None) -> list[Responsibility]:
    """One to three relevant responsibilities, in stable recipe order; with
    none matching, ``default`` (the general role unless given)."""
    text = " ".join((job, *apps)).lower()
    selected = [role for role in RESPONSIBILITIES if any(word in text for word in role.words)
                or (role.key == "coding" and _BUILD_WEB_ARTIFACT.search(job))]
    return (selected or [default or DEFAULT_RESPONSIBILITY])[:3]


def _member_responsibility(entry: HireTeamMember, *, browser_requested: bool) -> Responsibility:
    if entry.kind == "specialist":
        name = entry.name.casefold()
        if name in _BROWSER_NAMES:
            return BROWSER
        key = entry.key.casefold().replace("_", " ").replace("-", " ")
        if browser_requested or key in _BROWSER_NAMES:
            for role in RESPONSIBILITIES:
                if name in (role.label.casefold(), role.node_type.replace("_", " ")):
                    return role
        if key in _BROWSER_NAMES:
            return BROWSER
    return next((role for role in RESPONSIBILITIES if role.key == entry.key), None) or select_responsibilities(entry.responsibility)[0]


def _team_responsibilities(team: list[HireTeamMember], *, browser_requested: bool) -> list[Responsibility]:
    roles = [_member_responsibility(entry, browser_requested=browser_requested) for entry in team]
    if browser_requested and BROWSER not in roles:
        for index, (entry, role) in enumerate(zip(team, roles)):
            if entry.kind == "specialist" and role.node_type == "web_agent":
                roles[index] = BROWSER
                break
    return roles


def _has_browser_app(apps: Iterable[AppSpec | None]) -> bool:
    return any(tool.type == "browser" for app in apps if app is not None for tool in app.tools)


def team_preview(job: str, apps: Iterable[str] = (), *, browser_app: bool = False) -> list[dict[str, str]]:
    """Only ordinary-language responsibilities cross the normal-mode UI."""
    selected = select_responsibilities(job, (*apps, BROWSER.label) if browser_app else apps)
    # Work explicitly requesting a software deliverable needs a coding
    # specialist even when the routine also mentions research and a calendar.
    if len(selected) > 2 and any(role.key == "coding" for role in selected):
        selected = sorted(selected, key=lambda role: role.key != "coding")
    if browser_app:
        selected = [BROWSER, *(role for role in selected if role.node_type != "web_agent")]
    return [{"key": role.key, "name": role.label, "responsibility": role.description,
             "kind": "specialist", "reports_to": "orchestrator"} for role in selected[:2]]


def preview_from_reply(job: str, raw_reply: str, *, selected_apps: dict[str, AppSpec | None] | None = None) -> list[dict[str, str]]:
    """Use the reviewed routine, so ordinary-language changes change the team."""
    from services.employees.setup_reply import hire_app_names, parse_reply, usable_elements

    if selected_apps is None:
        selected_apps = {name: resolve_app(name) for name in hire_app_names(raw_reply)}
    browser_app = _has_browser_app(selected_apps.values())
    text = [job]
    for element in usable_elements(parse_reply(raw_reply).spec):
        props = element["props"]
        if element["type"] == "Button" and element["press"][0] == "hire_employee":
            from services.employees.hire_request import HireEmployeeRequest
            from pydantic import ValidationError
            proposed = element["press"][1].get("team")
            if proposed is not None:
                try:
                    preview = HireEmployeeRequest(idempotency_key="preview", job=job, name="Setup", role="Setup",
                                                  steps=[], team=proposed)
                except ValidationError:
                    continue  # Fall back to a proposal based on the routine.
                team = preview.team
                if browser_app and BROWSER not in _team_responsibilities(team, browser_requested=True):
                    if len(team) == 2:
                        text.extend(entry.responsibility for entry in team)
                        continue  # Build a compatible two-role proposal for the owner to review.
                    key = "browser_agent" if any(entry.key == BROWSER.key for entry in team) else BROWSER.key
                    team.append(HireTeamMember(key=key, name=BROWSER.label, responsibility=BROWSER.description))
                return [entry.model_dump() for entry in team]
        elif element["type"] == "AgentCard":
            text.append(str(props.get("role") or ""))
        elif element["type"] == "Plan":
            text.extend(str(step.get("title") or "") for step in props.get("steps", []) if isinstance(step, dict))
    return team_preview("\n".join(text), selected_apps, browser_app=browser_app)


def _repoint(value: Any, old: str, new: str) -> Any:
    if isinstance(value, dict):
        return {key: _repoint(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [_repoint(item, old, new) for item in value]
    return new if value == old else value


def _connect_lead_and_talk_tools(built: Any, workflow_id: str, lead: str, talk: str, *, legacy_conversion: bool) -> None:
    from services.employee_team_connection import employee_skill_parameters, manager_review_additions, task_manager_additions
    from services.employees.builder import BuildError

    by_id = {node["id"]: node for node in built.nodes}
    talk_position = by_id[talk]["position"]
    talk_x, talk_y = talk_position["x"], talk_position["y"]
    if legacy_conversion:
        kits = (manager_review_additions(lead, (360, -420), name="Lead"),
                task_manager_additions(talk, (talk_x - 220, talk_y + 180), ref="talk_task_manager", label="Talk Task Manager"))
        # A base app/schedule hire shares its library holder between both roles.
        # Separate the lead first so Talk keeps the original library node and ID.
        holders = (("lead", lead, "Lead instructions", (120, -240)),
                   ("talk", talk, "Talk instructions", (talk_x + 220, talk_y + 180)))
    else:
        # A new hire's AI Employee leads as one the editor creates does
        # (agent_additions); its Orchestrator came with its own.
        kits = (manager_review_additions(talk, (talk_x, talk_y)),)
        holders = (("lead", talk, "Lead instructions", (talk_x + 220, talk_y + 180)),)
    nodes = [node for kit in kits for node in kit.nodes]
    edges = [edge for kit in kits for edge in kit.edges]
    for role, owner, label, position in holders:
        key = f"{role}_skills"
        links = [edge for edge in built.edges if edge["target"] == owner and edge["targetHandle"] == "input-skill"
                 and by_id[edge["source"]]["type"] == "masterSkill"]
        if len(links) > 1:
            raise BuildError("invalid_skill_ownership", f"Choose one Skills node for the {role} before creating this team")
        parameters = {}
        private_holder = None
        if links:
            holder = links[0]["source"]
            shared = any(edge["source"] == holder and edge["target"] != owner for edge in built.edges)
            if not shared or role == "talk":
                parameters = deepcopy(built.parameters.get(holder) or {})
            if shared:
                built.edges.remove(links[0])
            else:
                private_holder = holder
        config = parameters.get("skills_config") or {}
        # A new hire's library skills sit beside its lead instructions.
        if not legacy_conversion or not (config.keys() - {"skill"}):
            defaults = employee_skill_parameters(role)
            parameters = {**defaults, **parameters, "skills_config": {**defaults["skills_config"], **config}}
        if private_holder:
            built.parameters[private_holder] = parameters
            built.node_roles[key] = private_holder
        else:
            nodes.append(NewNode(key, "masterSkill", label, parameters, position))
            edges.append(skill_edge(key, owner))
    placed = add_to_graph(workflow_id, {"nodes": built.nodes, "edges": built.edges}, GraphAdditions(nodes=nodes, edges=edges))
    built.nodes, built.edges = placed.graph["nodes"], placed.graph["edges"]
    built.parameters.update(placed.parameters)
    built.node_roles.update(placed.node_ids)


def _answer_talk_on_worker(built: Any, worker: str, introduction: str) -> None:
    """One AI Employee takes both its app or schedule trigger and Talk, as in
    the editor's AI Employee example (.opencompany/workflows/AI_Employee.json).

    The separate Talk agent gives way to the worker, which takes Talk's tools
    and, when it has none, Talk's Context. With no prompt the worker reads
    whichever trigger started the run. Talk's Reply in Chat also posts a
    schedule's reports, so Post to Talk goes. An app reply's gate stops in
    Talk's runs, and Reply in Chat in the app's. One edge condition that holds
    lets a node run, so the worker's edge into a node that stops carries none:
    the gate and Reply in Chat drop an empty or NO_REPLY answer themselves.
    """
    from services.approvals.contract import send_condition
    from services.graph_build import repoint_template_labels

    roles = built.node_roles
    talk, talk_trigger, talk_reply = roles["talk_agent"], roles["talk_trigger"], roles.get("talk_reply")
    nodes = {node["id"]: node for node in built.nodes}
    talk_context = roles.pop("talk_context", None)
    kept = talk_context if talk_context and "context" not in roles else None
    if kept:
        roles["context"] = kept
        nodes[kept]["data"].update(context_data(worker))
    schedule = built.trigger.get("kind") == "schedule"
    gone = {node for node in (talk, roles.pop("report_post", None), None if kept else talk_context) if node}
    worker_tools = {nodes[edge["source"]]["type"] for edge in built.edges
                    if edge["target"] == worker and edge.get("targetHandle") == "input-tools"}
    # Each node that stops, with the trigger whose runs it stops in.
    stops = {target: trigger for target, trigger in (
        (roles.get("gate"), talk_trigger), (None if schedule else talk_reply, roles["trigger"])) if target}
    edges = []
    for edge in built.edges:
        if edge["target"] == talk and edge.get("targetHandle") == "input-tools":
            if nodes[edge["source"]]["type"] not in worker_tools:
                edges.append({**edge, "target": worker})
        elif edge["source"] == kept:
            edges.append({**edge, "target": worker})
        elif not {edge["source"], edge["target"]} & gone and not (edge["source"] == worker and edge["target"] in stops):
            edges.append(edge)
    edges.append(main_edge(talk_trigger, worker).to_dict())
    if talk_reply and talk_reply not in stops:
        edges.append(main_edge(worker, talk_reply, send_condition()).to_dict())
    for target, trigger in stops.items():
        edges += [main_edge(worker, target).to_dict(), main_edge(trigger, target, TRIGGER_NOT_FIRED).to_dict()]
    built.edges = edges
    built.nodes = [node for node in built.nodes if node["id"] not in gone]
    for node_id in gone:
        built.parameters.pop(node_id, None)
    if talk_reply:
        built.parameters[talk_reply] = repoint_template_labels(built.parameters.get(talk_reply, {}), {
            label_key(nodes[talk]["data"]["label"]).lower(): label_key(nodes[worker]["data"]["label"])})
    built.parameters[worker]["prompt"] = ""
    built.parameters[worker]["system_message"] += f"\n{introduction}"
    roles["talk_agent"] = worker


def build_team(built: Any, inputs: Any, *, legacy_conversion: bool = False) -> Any:
    """Compose configured specialists with isolated Context and a Talk contact.

    A new hire is wired as the editor wires an AI Employee: its trigger(s)
    feed the AI Employee, which answers in Talk or through its app's gate and
    leads an Orchestrator on its team handle, which leads the specialists. It
    records no team plan. A conversion (``legacy_conversion``) keeps its
    version 2 plan, whose job boundary decides when reviewed output reaches
    the delivery nodes. Specialists are never wired to delivery nodes.
    """
    from services.employees.builder import BuildError
    from services.employees.policy import SKILL_TOOL_ENTRY, SKILL_TOOL_NAME
    from services.employees.prompt import TALK_TEAM_CHANGES, PromptInputs, build_system_message, neutralize_templates
    from services.node_registry import get_node_class

    built = deepcopy(built)
    manager_type = "ai_employee" if legacy_conversion else "orchestrator_agent"
    if not inputs.allowed("ai_employee") or not inputs.allowed(manager_type):
        raise BuildError("not_allowed", "Team-based employees are not available")
    if get_node_class("taskManager") is None or not inputs.allowed("taskManager"):
        raise BuildError("not_allowed", "The Task Manager required for a team-based employee is not available")
    if get_node_class("masterSkill") is None or not inputs.allowed("masterSkill"):
        raise BuildError("not_allowed", "Team instructions are not available")
    roles = built.node_roles
    original = roles["agent"]
    manual = built.trigger.get("kind") == "manual"
    ids = NodeIds(inputs.workflow_id, built.nodes)
    labels = Labels(node["data"]["label"] for node in built.nodes)
    model = inputs.agent_model()
    original_parameters = deepcopy(built.parameters[original])
    # The existing Talk line keeps its Chat trigger, reply, Context and library
    # skills; allocate a canonical ID of the new node type before persistence.
    talk = roles["talk_agent"]
    if not legacy_conversion and not manual:
        app = next((app.name for app in inputs.apps if app.id == built.trigger.get("app")), None)
        _answer_talk_on_worker(built, original, (
            f"Each run starts from one message: from {app}, answered through your approval gate, or from your owner "
            "in Talk, answered in Talk." if app else
            "Your schedule starts some runs and your owner's Talk messages start others. When your input is the "
            "schedule's timing details instead of a message, it is time for your routine: do it now, then report."))
        talk = original
    if not legacy_conversion:
        new_talk = ids.next("ai_employee")
        built.nodes = _repoint(built.nodes, talk, new_talk)
        built.edges = _repoint(built.edges, talk, new_talk)
        built.parameters[new_talk] = built.parameters.pop(talk)
        built.node_roles = roles = _repoint(roles, talk, new_talk)
        talk = new_talk
    chat_node = next(node for node in built.nodes if node["id"] == talk)
    if not legacy_conversion:
        chat_node["type"] = "ai_employee"
    chat_label = chat_node["data"]["label"]
    # A manual employee already has the desired conversational contact. A
    # separately triggered employee already has a distinct Talk line.
    if not legacy_conversion:
        # Every new hire gets a fresh Orchestrator, built as the editor builds one.
        from services.employee_team_connection import agent_additions
        placed = add_to_graph(inputs.workflow_id, {"nodes": built.nodes, "edges": built.edges}, agent_additions(
            manager_type, dict(model), (360, -420), label="Orchestrator", prefix="orchestrator_"))
        built.nodes, built.edges = placed.graph["nodes"], placed.graph["edges"]
        built.parameters.update(placed.parameters)
        lead = placed.node_ids["orchestrator_agent"]
        lead_label = next(node for node in built.nodes if node["id"] == lead)["data"]["label"]
        roles.update(agent=lead, orchestrator=lead, orchestrator_context=placed.node_ids["orchestrator_context"],
                     orchestrator_task_manager=placed.node_ids["orchestrator_task_manager"],
                     orchestrator_task_trigger=placed.node_ids["orchestrator_task_trigger"],
                     orchestrator_skills=placed.node_ids["orchestrator_lead_skills"])
        # add_to_graph numbered and labelled those nodes: count past them.
        ids = NodeIds(inputs.workflow_id, built.nodes)
        labels = Labels(node["data"]["label"] for node in built.nodes)
    elif manual:
        lead = ids.next(manager_type)
        lead_label = labels.take(f"{inputs.request.name} team lead" if legacy_conversion else "Orchestrator")
        built.nodes.append(graph_node(lead, manager_type, lead_label, (360, -420)))
        built.parameters[lead] = {**original_parameters, **model}
        roles["agent"] = lead
    else:
        lead = ids.next("orchestrator_agent")
        built.nodes = _repoint(built.nodes, original, lead)
        built.edges = _repoint(built.edges, original, lead)
        built.parameters[lead] = built.parameters.pop(original)
        built.node_roles = roles = _repoint(roles, original, lead)
        orchestrator = next(node for node in built.nodes if node["id"] == lead)
        orchestrator["type"] = "orchestrator_agent"
        original_label = orchestrator["data"]["label"]
        lead_label = orchestrator["data"]["label"] = labels.take("Orchestrator")
        # App delivery templates refer to the original agent's response.
        # Chat now authors that result, including the draft at an approval gate.
        from services.graph_build import repoint_template_labels
        for role in ("gate", "reply", "notify", "report_post"):
            if role in roles:
                node_id = roles[role]
                built.parameters[node_id] = repoint_template_labels(built.parameters.get(node_id, {}),
                                                                     {label_key(original_label).lower(): label_key(chat_label)})
    # Every member owns its Context, including leads reached by public apps.
    if legacy_conversion and (manual or "context" not in roles):
        context_id = ids.next(CONTEXT_TYPE)
        built.nodes.append(graph_node(context_id, CONTEXT_TYPE, labels.take("Work context"), (80, -420), context_data(lead)))
        built.edges.append(context_edge(context_id, lead).to_dict())
        roles["context"] = context_id
    from services.employee_team_connection import TALK_CONNECTION_VERSION, employee_team_edge
    team_edge = employee_team_edge(lead, talk) if legacy_conversion else Edge(lead, "output-top", talk, "input-teammates")
    built.edges.append(team_edge.to_dict())
    if legacy_conversion:
        built.parameters[talk]["system_message"] += (
            f"\nYou are the owner's conversational contact. {TALK_TEAM_CHANGES}\n"
            "For work the current team can perform, use submit_job(instructions) to give one mission to your team, "
            "acknowledge promptly, and explain that the reviewed result will arrive here later. "
            "An assignment receipt is progress, never the final result. Never impersonate a specialist or bypass approval. "
            "Use get_job_status before claiming work has started, reporting progress, or submitting the same request again. "
            "A queued job has not started, and an acknowledgement is not completed work. "
        )
    # A new hire's Orchestrator is the editor's: its type's own role, with no
    # words from the hire. A conversion's lead keeps the text written for it.
    if legacy_conversion:
        lead_instructions = original_parameters["system_message"]
        if manual:
            lead_instructions = build_system_message(PromptInputs(
                request=inputs.request, owner=inputs.owner, delivery="review",
                unsupported_apps=inputs.unsupported_apps, has_memory=inputs.memory, has_canvas=True,
            ))
        built.parameters[lead]["system_message"] = (
            lead_instructions + "\nYou coordinate and review this employee's specialist team. "
            "Use your connected Task Manager's spawn_<teammate>(instructions, after?) to create independent agents and reviewed tasks. Explain success "
            "in the instructions and declare dependencies explicitly. Review submitted results with get_task or inspect_task; "
            "accept_task only when the instructions are satisfied, otherwise request_changes with feedback or reassign. "
            "Use assign_task to reuse an agent and retry_task to retry existing work. "
            "Finish the team after all required work is accepted. Then provide one reviewed result. "
            "Do not present an assignment acknowledgement as completed work. Do not independently publish through apps."
        )
    brief = "\n".join((inputs.request.job, inputs.request.role, *(step.title for step in inputs.request.steps)))
    apps = [app.name for app in inputs.apps]
    browser_app = _has_browser_app(inputs.apps)
    browser_requested = browser_app or any(word in inputs.request.job.lower() for word in ("browser", "website"))
    if legacy_conversion:
        # Conversion keeps its historical worker in the App tasks slot, which
        # conversion.py reuses by the key "operations".
        reviewed = [HireTeamMember(key=role.key, name=role.label, responsibility=role.description)
                    for role in select_responsibilities(brief, apps, default=OPERATIONS)]
        # A separately triggered employee keeps its historical worker during
        # conversion. Give that worker a distinct slot on a browser-only team.
        if original != talk and _team_responsibilities(reviewed, browser_requested=browser_requested) == [BROWSER]:
            role = OPERATIONS
            reviewed.append(HireTeamMember(key=role.key, name=role.label, responsibility=role.description))
    else:
        reviewed = inputs.request.team if inputs.request.team is not None else [
            HireTeamMember(**entry) for entry in team_preview(brief, apps, browser_app=browser_app)]
    selected = _team_responsibilities(reviewed, browser_requested=browser_requested)
    if browser_app and BROWSER not in selected:
        raise BuildError("browser_agent_required", "Add a Browser Agent to the reviewed team to use the Web browser app.")
    member_ids: dict[str, str] = {"orchestrator": lead}
    members: list[dict[str, Any]] = []
    for index, (responsibility, entry) in enumerate(zip(selected, reviewed), 1):
        node_type = "ai_employee" if entry.kind == "employee" else responsibility.node_type
        if get_node_class(node_type) is None or not inputs.allowed(node_type):
            if node_type == "browser_agent":
                raise BuildError("not_allowed", "The Browser Agent required for this team is not available")
            if node_type == "coding_agent":
                raise BuildError("not_allowed", "The coding specialist required to build this software is not available")
            node_type = "aiAgent"
        if not inputs.allowed(node_type):
            raise BuildError("not_allowed", f"A teammate for {responsibility.description.lower()} is not available")
        member = ids.next(node_type)
        member_ids[entry.key] = member
        member_label = labels.take(entry.name)
        built.nodes.append(graph_node(member, node_type, member_label, (360 + 360 * index, -420), {"responsibility": entry.responsibility}))
        config = {SKILL_TOOL_NAME: dict(SKILL_TOOL_ENTRY)}
        if legacy_conversion:
            instruction = neutralize_templates(
                f"Your responsibility is: {entry.responsibility}. You work for {inputs.request.name}, whose job is: {inputs.request.job}. "
                "Work only on the assigned mission and supplied context. Respect its dependencies and acceptance criteria. "
                "Return evidence, the result, and any unresolved limitations to the lead for review. "
                "Do not send final replies to the owner or app recipients. Sending or changing things still requires the employee's approval rule."
            )
            if entry.kind == "employee":
                instruction += " Delegate through your Task Manager to connected workers, review their results, then return your own submission."
            built.parameters[member] = {"system_message": instruction, "prompt": "Complete your assigned task and submit the result for lead review.", **model}
            if node_type == "browser_agent":
                from services.browser_agent_recipe import BROWSER_AGENT_ROLE
                built.parameters[member]["system_message"] = BROWSER_AGENT_ROLE + "\n" + instruction
            config[f"employee-{responsibility.key}"] = {"enabled": True, "instructions": instruction, "description": responsibility.description, "isCustomized": False}
        else:
            # A new hire adds each teammate as the editor creates it. A
            # specialized agent keeps its own role, untouched; an agent with
            # none of its own takes its responsibility as its System Message,
            # as an editor user writes one.
            from services.agent_role import WRITTEN_ROLE_TYPES
            built.parameters[member] = dict(model)
            if node_type in WRITTEN_ROLE_TYPES:
                built.parameters[member]["system_message"] = neutralize_templates(f"Your responsibility is: {entry.responsibility}.")
            elif node_type == "browser_agent":
                from services.browser_agent_recipe import BROWSER_AGENT_ROLE
                built.parameters[member]["system_message"] = BROWSER_AGENT_ROLE
        context_id = ids.next(CONTEXT_TYPE)
        built.nodes.append(graph_node(context_id, CONTEXT_TYPE, labels.take(f"{responsibility.label} context"), (360 + 360 * index, -600), context_data(member)))
        built.edges.append(context_edge(context_id, member).to_dict())
        roles[f"specialist_{index}"] = member
        roles[f"specialist_{index}_context"] = context_id
        # Library instructions go only to specialists whose responsibilities
        # match their declared name/description, never to the whole catalogue.
        for skill in inputs.skills:
            if any(word in (skill.name + " " + skill.description).lower() for word in responsibility.words):
                from services.employees.policy import check_skill

                if check_skill(skill.name).allowed and skill.instructions.strip():
                    config[skill.name] = {"enabled": True, "instructions": skill.instructions, "description": skill.description, "isCustomized": False}
        skill_id = None
        if len(config) > 1:
            skill_id = ids.next("masterSkill")
            built.nodes.append(graph_node(skill_id, "masterSkill", labels.take(f"{responsibility.label} instructions"), (360 + 360 * index, -240)))
            built.parameters[skill_id] = {"skill_folder": "assistant", "skills_config": config}
            built.edges.append(skill_edge(skill_id, member).to_dict())
            roles[f"specialist_{index}_skills"] = skill_id
        members.append({"node_id": member, "node_type": node_type, "responsibility": entry.responsibility,
                        "role": entry.key, "context_node_id": context_id, "skill_node_id": skill_id, "tools": [], "skills": list(config)[1:]})
    for member, entry in zip(members, reviewed):
        parent = member_ids[entry.reports_to]
        member["parent_node_id"] = parent
        built.edges.append(Edge(member["node_id"], "output-top", parent, "input-teammates").to_dict())
    # Move app and research tools from the lead/contact to the relevant
    # specialist. The lead keeps coordination tools; Talk keeps Builder/UI
    # and submits jobs for app work. Per-member memory never shares a
    # Context or conversational state with another member.
    nodes = {node["id"]: node for node in built.nodes}
    app_types: dict[str, str] = {tool.type: app.name for app in inputs.apps for tool in app.tools}
    app_types.update({app.talk_send.type: app.name for app in inputs.apps if app.talk_send is not None})
    movable = {"duckduckgoSearch", *app_types}
    original_tools = [edge["source"] for edge in built.edges if edge.get("target") in {lead, talk} and edge.get("targetHandle") == "input-tools" and nodes[edge["source"]]["type"] in movable]
    built.edges = [edge for edge in built.edges if not (edge.get("source") in original_tools and edge.get("target") in {lead, talk} and edge.get("targetHandle") == "input-tools")]
    if not members:
        unused = set(original_tools) - {edge[end] for edge in built.edges for end in ("source", "target")}
        built.nodes = [node for node in built.nodes if node["id"] not in unused]
        built.parameters = {key: value for key, value in built.parameters.items() if key not in unused}
        built.node_roles = roles = {key: value for key, value in roles.items() if value not in unused}
        original_tools = []
    for tool in dict.fromkeys(original_tools):
        node_type = nodes[tool]["type"]
        if node_type == "browser":
            recipient = next((member for member in members if member["node_type"] == "browser_agent"), None)
            if recipient is None:
                raise BuildError("browser_agent_required", "Add a Browser AI Agent to use the Web browser app.")
        else:
            text = (app_types.get(node_type, "research") + " " + node_type).lower()
            recipient = None
            if node_type not in app_types:
                # Web search, the one tool here no app owns, goes to the research
                # specialist, else to a general member, which has no tools of
                # its own for its custom role.
                recipient = (next((member for member, role in zip(members, selected) if role.key == "research"), None)
                             or next((member for member, role in zip(members, selected) if role is GENERAL), None))
            recipient = recipient or next((member for member, role in zip(members, selected) if any(word in text for word in role.words)), None)
            recipient = recipient or next((member for member in members if member["role"] == "operations"), members[0])
        built.edges.append(tool_edge(tool, recipient["node_id"]).to_dict())
        recipient["tools"].append(tool)
    # Complete Browser specialists through the same recipe as canvas/Builder,
    # reusing the private Browser tool already assigned from the saved app.
    from services.browser_agent_recipe import browser_agent_additions
    for member in members:
        if member["node_type"] != "browser_agent":
            continue
        browser = next((tool for tool in member["tools"] if nodes[tool]["type"] == "browser"), None)
        position = next(node["position"] for node in built.nodes if node["id"] == member["node_id"])
        key = next(key for key, value in roles.items() if key.startswith("specialist_") and value == member["node_id"]) + "_skills"
        # With no library skill for it, the browser's own skills come in their
        # own node, as the editor creates them; else they join that holder.
        holder = roles.get(key)
        additions = browser_agent_additions(agent_ref=member["node_id"], browser_node_id=browser,
            create_agent=False, create_context=False, create_skills=holder is None, fresh_skills=holder is None,
            position=(position["x"], position["y"]))
        if any(not inputs.allowed(node.type) for node in additions.nodes):
            raise BuildError("not_allowed", "Browser tools are not available")
        placed = add_to_graph(inputs.workflow_id, {"nodes": built.nodes, "edges": built.edges}, additions)
        built.nodes, built.edges = placed.graph["nodes"], placed.graph["edges"]
        built.parameters.update(placed.parameters)
        member["tools"].extend(node["id"] for node in placed.nodes if node["type"] != "masterSkill")
        if holder is None:
            roles[key] = member["skill_node_id"] = placed.node_ids["skills"]
            continue
        default_skills = browser_agent_additions(create_agent=False, create_context=False, fresh_skills=True).nodes
        config = next(node.params["skills_config"] for node in default_skills if node.type == "masterSkill")
        built.parameters[holder]["skills_config"].update(config)
    # Fresh Coding specialists receive the same Pi tools as canvas/Builder.
    # Reuse any explicitly assigned tools rather than duplicating them.
    from services.coding_agent_recipe import coding_agent_additions
    for member in members:
        if member["node_type"] != "coding_agent":
            continue
        position = next(node["position"] for node in built.nodes if node["id"] == member["node_id"])
        connected_types = tuple(node["type"] for node in built.nodes if node["id"] in member["tools"])
        additions = coding_agent_additions(agent_ref=member["node_id"],
            create_agent=False, create_context=False, exclude_tool_types=connected_types,
            position=(position["x"], position["y"]))
        if any(not inputs.allowed(node.type) for node in additions.nodes):
            raise BuildError("not_allowed", "Pi coding tools are not available")
        placed = add_to_graph(inputs.workflow_id, {"nodes": built.nodes, "edges": built.edges}, additions)
        built.nodes, built.edges = placed.graph["nodes"], placed.graph["edges"]
        built.parameters.update(placed.parameters)
        member["tools"].extend(node["id"] for node in placed.nodes)
    # Keep one memory per member. A legacy Talk line may share the worker's
    # memory: remove that binding and give each agent its own instance.
    memories = {node["id"] for node in built.nodes if node["type"] == "simpleMemory"}
    owned_memories = {agent: next((edge["source"] for edge in built.edges
                                 if edge.get("target") == agent and edge.get("targetHandle") == "input-tools"
                                 and edge.get("source") in memories), None)
                      for agent in [lead, talk]}
    built.edges = [edge for edge in built.edges if not (edge.get("source") in memories and edge.get("targetHandle") == "input-tools")]
    agents = [lead, talk, *(member["node_id"] for member in members)]
    used_memories = set()
    if inputs.memory:
        for index, agent in enumerate(agents):
            original_memory = owned_memories.get(agent)
            memory = original_memory if original_memory not in used_memories else None
            if memory is None:
                if not inputs.allowed("simpleMemory"):
                    raise BuildError("not_allowed", "Employee memory is not available")
                memory = ids.next("simpleMemory")
                built.nodes.append(graph_node(memory, "simpleMemory", labels.take("Memory"), (170 * index, -60)))
                if original_memory in built.parameters:
                    built.parameters[memory] = deepcopy(built.parameters[original_memory])
            used_memories.add(memory)
            built.edges.append(tool_edge(memory, agent).to_dict())
            if index > 1:
                members[index - 2]["tools"].append(memory)
    # Task events are scoped to this lead, and use the canonical task input.
    if not inputs.allowed("taskTrigger"):
        raise BuildError("not_allowed", "Team review is not available")
    coordination = {"writeTodos", "canvas"}
    if not legacy_conversion:
        # A new hire delivers on the canvas, as the editor wires an AI
        # Employee; its coordination tools go to the Orchestrator.
        for edge in built.edges:
            if edge.get("target") == talk and edge.get("targetHandle") == "input-tools" and nodes.get(edge["source"], {}).get("type") in coordination:
                edge["target"] = lead
    else:
        # A receipt and a reviewed result have different paths. Only the
        # durable job delivery node may enter the existing approval/delivery
        # subgraph. Captured trigger outputs, including recipients, are restored
        # by that boundary rather than reconstructed from an agent's text.
        delivery_ids = [roles[key] for key in ("gate", "reply", "notify", "report_post") if key in roles]
        final_reply = ids.next("chatReply")
        built.nodes.append(graph_node(final_reply, "chatReply", labels.take("Reviewed result"), (1080, -420)))
        built.parameters[final_reply] = {"message": ref(label_key(lead_label), "response")}
        roles["job_reply"] = final_reply
        if manual:
            delivery_ids.append(final_reply)
            # The contact retains its existing chatReply acknowledgement.
            for edge in list(built.edges):
                if edge.get("target") == talk and edge.get("targetHandle") == "input-tools" and nodes.get(edge["source"], {}).get("type") in coordination:
                    edge["target"] = lead
        else:
            built.edges = [edge for edge in built.edges if not (
                edge.get("targetHandle") == "input-main" and (
                    edge.get("target") in delivery_ids and edge.get("source") in {lead, roles["trigger"]}
                    or edge.get("source") == roles["trigger"] and edge.get("target") == lead
                )
            )]
            built.edges.append(main_edge(roles["trigger"], talk).to_dict())
    built.edges = [edge for edge in built.edges if not (
        edge.get("target") == talk and edge.get("targetHandle") == "input-tools"
        and nodes.get(edge["source"], {}).get("type") in {"writeTodos", "canvas"}
    )]
    # Date-sensitive work preserves the owner's timezone, with one clock
    # instance per agent rather than a shared callable node.
    clock = next((node["id"] for node in built.nodes if node["type"] == "currentTimeTool"), None)
    if clock:
        for index, agent in enumerate(agents):
            if any(edge.get("target") == agent and edge.get("targetHandle") == "input-tools"
                   and nodes.get(edge.get("source"), {}).get("type") == "currentTimeTool" for edge in built.edges):
                continue
            private_clock = ids.next("currentTimeTool")
            built.nodes.append(graph_node(private_clock, "currentTimeTool", labels.take("Clock"), (170 * index, 120)))
            built.parameters[private_clock] = deepcopy(built.parameters.get(clock, {}))
            built.edges.append(tool_edge(private_clock, agent).to_dict())
    for member in members:
        member["tools"] = list(dict.fromkeys(edge["source"] for edge in built.edges
                                            if edge.get("target") == member["node_id"]
                                            and edge.get("targetHandle") == "input-tools"))
    # Replaced canonical lead IDs must also be reflected in edge identities.
    for edge in built.edges:
        edge["id"] = f'e-{edge["source"]}-{edge["sourceHandle"]}-{edge["target"]}-{edge["targetHandle"]}'
    _connect_lead_and_talk_tools(built, inputs.workflow_id, lead, talk, legacy_conversion=legacy_conversion)
    if legacy_conversion:
        built.team_plan = {"version": 2, "recipe": "ai_employee", "lead_node_id": lead, "talk_node_id": talk,
                           "task_manager_node_id": roles["task_manager"], "talk_task_manager_node_id": roles["talk_task_manager"],
                           "lead_skill_node_id": roles["lead_skills"], "talk_skill_node_id": roles["talk_skills"],
                           "talk_connection_version": TALK_CONNECTION_VERSION, "members": members,
                           "model": model, "requires": ["temporal", "agent_workflow"], "delivery_node_ids": delivery_ids,
                           "talk_delivery_node_ids": [final_reply]}
        for member in members:
            member.pop("parent_node_id")
            member.pop("skill_node_id")
        next(node for node in built.nodes if node["id"] == lead)["data"].update(
            employee_recipe_version=2, employee_team_plan=deepcopy(built.team_plan))
        return built
    # A teammate that is an AI Employee leads its own workers, with its own kit.
    from services.employee_team_connection import manager_review_additions
    for index, member in enumerate(members, 1):
        if member["node_type"] == "ai_employee":
            bundle = manager_review_additions(member["node_id"], (360 + 360 * index, -420), name=reviewed[index - 1].name)
            placed = add_to_graph(inputs.workflow_id, {"nodes": built.nodes, "edges": built.edges}, bundle)
            built.nodes, built.edges = placed.graph["nodes"], placed.graph["edges"]
            built.parameters.update(placed.parameters)
    # A run the AI Employee's Task Completed trigger starts reports reviewed
    # work in Talk. Like a Talk run it stays out of the app reply's gate, or a
    # schedule's report gate (services/task_trigger_routing.py).
    from services.task_trigger_routing import missing_review_stops
    for review, targets in missing_review_stops(talk, built.nodes, built.edges).items():
        built.edges += [main_edge(review, target, TRIGGER_NOT_FIRED).to_dict() for target in targets]
    # A new hire records no team plan: it runs as an AI Employee built in the
    # editor runs, and its graph's team handles say who reports to whom.
    roles.update(agent=talk, talk_agent=talk)
    built.team_plan = None
    return built
