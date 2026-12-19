# Managed AI employee teams

## New hires (built as the editor builds a team)

Hire builds a new employee as the editor builds an AI Employee team (builder
version 11 and later, `build_team` in
[team_recipe.py](../server/services/employees/team_recipe.py)); the editor's
**File → Hire an employee** opens the same Hire on Home. Hire shows editable
reporting lines before saving the workflow: up to two roles below the
Orchestrator, both reporting to it or a manager and its worker. The saved graph is
the team, and the hire records no team plan: `Employee.team_plan` is `{}` and
no node carries `employee_team_plan`. Hired and editor-built teams run the same
way.

```text
New message (app trigger) ─┐
Talk (chat trigger) ───────┴─> AI Employee (ai_employee)        answers the owner or the app's sender
                               └── Orchestrator (orchestrator_agent)   splits, assigns and reviews
                                   ├── Research (web_agent)
                                   └── Appointments (productivity_agent)
```

Each report's `output-top` connects to its manager's `input-teammates`: the
Orchestrator to the AI Employee, each specialist to the Orchestrator or to a
member AI Employee that manages it. The AI Employee (`node_roles` `agent` and
`talk_agent`) answers through Reply in Chat, or through an app reply's
approval gate. Each lead (the AI Employee, the Orchestrator, a member AI
Employee) has its own Task Manager and Task Completed trigger, made by the
editor's bundle (`agent_additions` in
[employee_team_connection.py](../server/services/employee_team_connection.py),
which Dev's palette also uses through `routers/agents.py`). The AI Employee's
Skills node holds the owner's library skills plus `team-delegation`, and the
Orchestrator has its own "Lead instructions" node (`team-delegation`). Every
member has its own Context and, when memory is on, its own Memory. Each
specialist owns the tools for its responsibility; the checklist and Canvas
go to the Orchestrator.

**How a request runs.** The AI Employee is a lead with no employee job: one
agent instance for the whole generation, which reads each firing's message
(an app event, a schedule tick, the owner's Talk message) in a turn of its
own ([Agent Teams](./agent_teams.md#identities-and-isolation)). It follows
`employee_handoff_prompt` ([agent_role.py](../server/services/agent_role.py)):
a `[handoff]` input is the new message or event that started the run, and a
request that needs work goes to its Orchestrator with the Orchestrator's spawn
tool. What follows depends on the firing:

- **The owner's Talk message.** It tells the owner what it started and ends
  the turn, so the chat run ends and the owner can write again. When the
  Orchestrator submits, the AI Employee's Task Completed trigger starts a run:
  the AI Employee reads the `[task_review]` input in a turn of its own, reads
  the task, accepts it or requests changes, and its answer is posted by Reply
  in Chat as a second message. A round that went back posts nothing.
- **An app event or a schedule tick.** It waits with `wait_for_agents` in the
  same turn, reviews the submitted task and answers, because that run's own
  answer is what the app's gate or the report sends.

This holds for a generation started with `lead_reply_version` (every Start
since 2026-12-19); an employee started earlier waits in the turn for every
firing until Reset and Start
([A lead that answers first](./agent_teams.md#a-lead-that-answers-first)).
Greetings, thanks, questions about itself and status questions it answers
without assigning work. The Orchestrator gives each part of the request to the specialist whose
tools fit, reviews what comes back and submits one result. A part no connected
specialist can do, it does with its own tools when it has them, or else says
which ability is missing. A member AI Employee manages its own workers the same
way. Any teammate with agents on its own Team input manages them, and its own
task submits only after the work it assigned is reviewed.

**One AI Employee, two triggers.** An app or schedule hire's trigger and
Talk's chat trigger both feed the AI Employee. Its prompt is empty, so it
reads whichever trigger started the run: an app event in that trigger's own
words (`TriggerNode.event_message`), Talk's message as written. A run holds
only the trigger that started it (`services/run_graph.py`,
`_build_run_graph` in `trigger_listener_workflow.py`). An edge from the other
trigger with the condition `{"field": "result.not_triggered", "operator":
"eq", "value": true}` (`TRIGGER_NOT_FIRED`) therefore stops its target in
exactly that trigger's runs: an app reply's approval gate stops in Talk's
runs, Reply in Chat in the app's runs, and a schedule hire's report gate in
Talk's runs. The AI Employee's Task Completed trigger carries the same edge
into whatever Talk's trigger stops (builder version 12; an older hire gets it
on Apply, Turn on Talk and Start, `_keep_reviews_out_of_gates` in
[upgrade.py](../server/services/employees/upgrade.py)): the run it starts
reports reviewed work in Talk, so it stays out of the gate.
`TRIGGER_NOT_FIRED` and the rule that reads these edges are in
[task_trigger_routing.py](../server/services/task_trigger_routing.py). The AI
Employee's own edges into those nodes carry no
condition, because any one edge condition that holds lets a node run; the
approval gate and Reply in Chat drop an empty or NO_REPLY answer themselves.
There is no separate "Talk with {name}" agent: the AI Employee takes Talk's
tools (Agent Builder, Show in chat) and, when it has no Context of its own,
Talk's Context. A schedule hire has no "Post to Talk": its one Reply in Chat
posts both Talk answers and routine reports.

The turn that answers a Talk message carries that message's chat run
(`run_scope` on its handoff), so the answer streams, Stop and the spend limit
work, and the owner's model pick, Generated UI, images and the chat guide
apply. The turn that reports returned work carries no chat run: its answer is
not streamed, and it is saved as a message of its own. A team edge is never
main flow: a run that starts at a teammate (the Orchestrator's own Task
Completed, say) does not run the AI Employee or its replies.

**What each agent is told.** Only the AI Employee carries the employee's
job, routine, rules and owner profile. The hire writes no System Message for
the Orchestrator or for a specialized specialist (research, appointments,
content, app tasks, development, browser): each keeps its agent type's own
role (`agent_role`) and the editor's defaults, and a Browser Agent's saved
System Message is its role, as the editor's browser bundle saves it. A plain
AI Agent member (a custom role, or the stand-in for a specialist type the
allowlist leaves out) and a member AI Employee get "Your responsibility is:
{responsibility}." as their System Message. No member gets a prompt. A
specialist gets a Skills node only when one of the owner's library skills
matches its role, apart from a Browser Agent's own browser skills; there is
no generated `employee-<role>` skill.

**Wake rule.** For an app hire, the "Wake me when" rule drafted at hire is
kept with the row's trigger (`Employee.trigger["wake_rule"]`) and read when
an event arrives (`wake_source` in
[triage.py](../server/services/employees/triage.py)). Only the app trigger's
events are judged, never the owner's Talk messages to the same AI Employee.
An event judged below 0.2 ends as `event_not_matched` before any model runs.
A rule saved from the Wake button applies from the next event, with no Apply.

A new hire has no employee jobs: no `submit_job` or `get_job_status`, no
outer task, no reviewer role, no parked turns, no owner decisions and no
delivery buttons. The reviewed result reaches the owner as the AI Employee's
reply: a second message in Talk for a Talk request, the run's own answer for
an app event or a schedule tick. The employee page lists the team's live tasks
(`get_employee_team_tasks`, [Normal Mode](./normal_mode.md#on-the-employees-page)).

The [team recipe tests](../server/tests/services/employees/test_team_recipe.py)
cover the graph, the [nested team tests](../server/tests/services/agent_instances/test_nested_team.py)
the managers below the Orchestrator, and the
[trigger wording tests](../server/tests/services/test_trigger_event_message.py)
`event_message`.

## Hires with a team plan (recipe v3)

An employee hired before builder version 11 keeps its version-3 team plan,
and everything in this section holds for it. Recipe v2 hires are under
[Earlier hires](#earlier-hires).

In these teams the Chat Employee owns the conversation. Its direct report is the Orchestrator.
The initial team can have up to two additional roles, including a manager with a worker.
For example, a research team of this kind looks like this.

```text
Chat Employee (ai_employee)                 talks with the user
└── Orchestrator (orchestrator_agent)       reviews the research
    └── Research manager (ai_employee)     reviews the sources
        └── Research specialist           gathers the sources
```

In the saved graph, each report's `output-top` connects to its immediate
manager's `input-teammates`. These edges describe who can assign work.
Chat and the Orchestrator each own their instructions, Context, Task Manager
and Task Completed trigger. The chat input and ordinary reply connect to Chat.

A greeting, clarification or status check stays with Chat. For substantive
work, Chat's Task Manager opens a job and assigns its outer board task to
the Orchestrator. Each manager assigns work to its direct reports through
its own Task Manager. Submitting a task returns it to the employee instance
that assigned that attempt. A manager can request changes on the same task,
or accept the submission and use it to finish its own assignment. Replaying
the initial chat submission reuses the job and outer task. Each delegated
task records the assigning node and agent run, which identify the immediate
manager and its upstream attempt even when jobs use the same canvas nodes.
A manager waiting for child work saves its turn and releases its execution
slot. Child submission or failure wakes that manager through its durable inbox.
The runtime does not bind `wait_for_agents` for recipe-v3 teams admitted with
`delegation_runtime_version` 1, so
the manager makes no model calls or Task Manager polls while its child is
working. A matching child decision request wakes the immediate manager; if the
manager escalates it, the owner's reply resumes Chat on the original task and
Chat routes its answer to the requester. Ordinary progress and peer messages do
not resume a parked turn.

A review reads the current task and records a decision with its `task_ref`.
If a reviewer reads the result and replies in prose without deciding, its inbox
queues one reminder for that revision. The reviewer can accept the work,
request a revision, or close a submitted or failed task with `cancel_task`
and the reason progress needs owner action. Closing a blocked submission
retains its evidence. An ordinary cancellation or a reset cannot authorize
delivery. Each parent reviews the blocker before it reaches Chat.

With the owner's "Skip reviews when sure" set, a teammate's submitted work
that a calibrated judgment is at least that sure completes its instructions is
accepted in its reviewer's claim, without a model turn, and the Work view
shows it as "Accepted automatically". Chat's review of the final answer is
never skipped ([Agent Teams](./agent_teams.md#reviewed-task-lifecycle),
[Judgment Service](./judgment_service.md#where-it-is-used)).

Chat reviews the Orchestrator's submission and writes the final answer on
the originating chat branch. A busy chat receives the answer when its current
turn finishes. After the conversation is cleared, open the original assignment
on Chat's Task Manager board to read the final answer. App jobs keep the
destination and approval gate captured at intake.

An app, webhook, polling or schedule event skips Chat's model: it becomes a
job at admission, and the Orchestrator is the first agent to call a model.
When the team plan has a wake rule ("Wake me when", drafted at hire and edited
from the Wake button), the prepare step that would admit an app, webhook or
polling event first asks whether the event calls for the employee's work. An
event judged below 0.2 ends as `event_not_matched`, with no job and no model
run. An empty rule, a schedule, and any doubt admit the event
([Judgment Service](./judgment_service.md#where-it-is-used)).

For a reviewed blocker, the delivery receipt tracks the explanation. Home
and `get_job_status` report `work_blocked`. A posted chat receipt directs
the owner to the original conversation. The outer assignment retains
Chat's explanation even after a conversation is cleared. Home distinguishes
a reviewed blocker from child tasks closed by the parent and displays the
status once for that request. The workflow-wide status carries no chat text.

Each manager's Task Completed node connects to its `input-task`. The event matches the assigning
employee before the node's status, worker and task filters are evaluated.
Standalone Task Completed nodes can observe matching events across employees.
Separate success and error filters can share an employee. Validation flags
overlapping filters on that employee. Redelivery uses the trigger node and
committed event identity to recognize the same firing.

Builder can add a specialist under a selected manager. Apply activates the
reviewed reporting lines for future work. If an assignment needs a missing
role, the owner can approve the change, apply it and start fresh work.
The configured delegation depth counts levels below the Orchestrator.

For regression coverage, the [single-slot Temporal test](../server/tests/temporal/test_employee_single_slot_integration.py)
runs the nested handoff with a scripted model and replays the recorded
histories. Set `TEMPORAL_TEST_CLI` to the local Temporal executable to run
it. The [hierarchy runtime tests](../server/tests/temporal/test_employee_hierarchy_runtime.py)
cover job and chat delivery, and the [app intake tests](../server/tests/temporal/test_employee_app_hierarchy.py)
exercise the captured app destination and triage by the wake rule. The
[auto-accept tests](../server/tests/services/agent_instances/test_auto_review.py)
cover review auto-accept.

## Earlier hires

Recipe v2 saves a Task Manager for the AI Employee lead and connects its
`output-tool` to the lead's `input-tools`. The team plan records the manager's
node ID. Opening that node in the editor shows the lead's task board.
Talk gets its own Task Manager for submitting jobs and checking their status.
Each role also gets a dedicated Master Skill node. Talk keeps its selected
library skills. The lead's default instructions cover assignment and review.
Hire connects the AI Employee's
top output to the Talk agent's Team input (`input-employee-team`). This edge
identifies the lead that receives `submit_job`. The submission starts a durable
job and returns a receipt. Talk can call `get_job_status` to check whether the
lead has assigned work or the job failed. The lead uses `spawn_<teammate>` to
assign work to a new specialist instance, then reviews the submitted result.

Start and Apply upgrade older v2 hires using their recorded lead and contact.
The upgrade adopts each role's existing managers and skill holders and adds
missing ones. Each admitted generation retains its own graph until Apply.
The Team input is excluded from ordinary graph execution, so a chat reply or
a scheduled lead run cannot trigger a second job through this edge.
In the editor, the canvas accepts a connection to the Team input only from
`output-top` of a node whose spec declares the `leadsEmployeeTeam` uiHint (the
AI Employee) to a node whose spec declares an `input-employee-team` handle
(`useReactFlowNodes`); `employee_team_connection_issues` checks the same at
save.

## Shared runtime and editing

Each concrete tool node has exactly one owning agent. Business capabilities
belong to the specialist responsible for the work. Its manager requests
that work through Task Manager. Private utilities such as clocks, memory and
checklists may use the same node type with separate configured instances.
Builder additions target one selected member, and never broadcast the same
callable node to the whole team. Existing shared bindings are separated when
that capability is updated, without resetting active work or other members.

On a hire with a team plan, job admission and reviewed delivery run off
canvas. The admitted graph captures
the team plan, original recipient outputs and parameter snapshot; durable job
records and Temporal activities retain restart, approval and uncertain-send
recovery. The graph contains the lead, specialists, Context/instructions,
taskTrigger and actual approval/output nodes, with no employeeJob forwarding
nodes. Saved recipe v1 graphs keep their existing nodes and execution paths.

The employee page always reads current detail. Its bounded twenty-row work view
shows native Task Manager assignments/reviews and public tool phases, with
five-second active snapshot polling and coalesced status refresh; idle polling
runs every fifteen seconds. Active managed turns also forward bounded Temporal
Workflow Streams milestones through the existing progress socket. The database
snapshot remains the reconnect and parked-turn source of truth. Neither path
shows prompts, task results or token deltas. Pauses, approvals, disconnects and
slow work show plain-text status and last activity. Raw internal reasoning is
never displayed. A new hire's team tasks have a list of their own
(`get_employee_team_tasks`): the live generation's tasks, each under the task
it was assigned from, read again every five seconds while one is open, and the
work view does not list them twice.

For newly started Temporal generations, Stop closes admission across the
controller, enrolled job/graph/detached roots and their attached agent children.
Admitted work and bookkeeping drain before Stopped is acknowledged. Resume
releases the same pending model/tool continuation without repeating recorded
completed tools. Queued events and the chat run's lane remain occupied while
stopped. Independent Workspace tasks and separately approved sends retain their
own lifecycle. See the [control contract](temporal-workflow-control.md) and
[chat protocol](chat_protocol.md) for revision guards, timeout reconciliation,
restart behavior and legacy compatibility.

Creation uses a stable owner-scoped key and payload hash, renewable lease,
atomic graph/parameter/metadata/grant save, and a recoverable activation
intent. Failed or abandoned builds keep the same workflow identity. A saved
team never falls back to single-agent execution when Temporal is unavailable.

Builder can inspect live contracts and search/read shipped Markdown by
manifest ID. Documentation is embedded for npm, desktop and Docker; archived
prose ranks after current documentation. Plugin schemas and locked fields
remain authoritative. Capability grants are scoped and revocable in Settings
and checked again inside the graph mutation. Public app messages cannot
approve expanded access. Execution approval for sending remains separate.

When the owner asks Chat to add a specialist, Agent Builder connects it to
the selected manager. With **Ask first** off, the owner's
request saves the specialist and its scoped tools directly. The same rule
applies when the owner equips an existing specialist. With **Ask first**
on, **Allow and add** in Access saves the reviewed change. Apply activates
the saved team for future work, after which that manager can assign a task.

Safe Apply pauses producer admission while allowing existing work and its reviews
to finish when generation execution admission is open. It cannot reopen a
stopped generation or drain reviews while Stop/held Resume closes admission.
It replaces future snapshots without Reset, preserving Context,
memory, chats, files, approvals and queued events. Paused employees stay
paused. “Stop work and apply” is the explicit interruption path. The editor's
Reset continues to clear execution state, and it also cancels the team's open
tasks and requests, queued ones included, which the terminated runs can no
longer close. It cancels an Apply still waiting too, so the next Start runs the
graph saved by then.

Conversion requires an owner review of a recognizable template graph and
keeps a full configuration snapshot. Custom graphs require Dev review.
Workflow IDs, accounts, schedules and existing conversations retain their
identity. Rollback refuses to overwrite later edits.

Independent rollout switches:

| Setting | Default | Purpose |
| --- | --- | --- |
| EMPLOYEE_TEAMS_ENABLED | true | New Hire/Builder team creation |
| EMPLOYEE_CAPABILITY_UPDATES_ENABLED | true | Reviewed capability expansion |
| EMPLOYEE_SAFE_APPLY_ENABLED | true | Apply saved changes without Reset |
| EMPLOYEE_TEAM_CONVERSION_ENABLED | false | Opt-in reviewed legacy conversion |

Existing single-agent employees continue executing. Conversion is never
automatic. Run backend, frontend, CLI, replay and distribution checks before
enabling conversion for an installation.

## Gmail intake and no-assignment rollout

Managed Gmail admission preserves the original trigger output and rendered
mission in the job's existing source JSON. Initial context uses readable text
and fits within the 20,000-character mission limit, including any shortening
notice. Literal instructions and other email fields are preserved. The
intrinsic read-only `employee_job_source` tool pages through `body_text`,
`original_body`, or `original_mission` with character offsets and pages up to
10,000 characters. Its job and assignment identities come from runtime scope;
agents cannot choose another job through tool arguments.

New admitted jobs have separate team identities even when email arrivals share
one deployment generation. Saved recipe v1 graphs retain their nodes, while
recipes v2 and v3 admit jobs off canvas. Existing bound teams and original recipients
remain attached across worker retries and resumes. A new hire admits no jobs:
its AI Employee reads each email as the Gmail trigger words it
(`TriggerNode.event_message`), in a turn of its own.

Upgrade workers normally. The polling payload correction changes child input
only: already-recorded empty child inputs remain historical, while queued and
future events use native polling dictionaries. No graph rewrite or database
migration is needed. The `employee-no-delegation-repair-v1` Temporal marker
allows one corrective delegation instruction within the existing iteration
budget. A queued durable assignment counts as progress. Exhausted or repeated
no-assignment finalization records `lead_no_assignments`, without publishing
the rejected draft or entering approval or sending.

Historical cleanup is deliberate and dry-run by default. From `server/`, using
the installation's existing database and Temporal settings:

```powershell
python -m services.employees.reconcile_jobs --workflow-id ID
python -m services.employees.reconcile_jobs --workflow-id ID --job-id JOB_ID
python -m services.employees.reconcile_jobs --workflow-id ID --job-id JOB_ID --apply
```

Review the content-free JSON decisions and exact run proof references before
applying. The service requires zero persisted assignments and an unambiguous
completed lead execution, verifies Continue-As-New chains, and rechecks
eligibility under the same transaction reservation used by task insertion.
Paused, reused, reset, ambiguous or unavailable executions and any approval or
delivery evidence are skipped. Repeated application is idempotent. The command
does not start model calls, workflows, approvals or sends, and there is no
periodic historical scanner.

Regression tests can use a disposable PostgreSQL server via
`TEST_POSTGRES_URL=postgresql+asyncpg://.../postgres`; the shared employee fixture
creates and drops a unique database per test. Real controller upgrade and
history replay checks use a native Temporal CLI selected with
`TEMPORAL_TEST_CLI`.
