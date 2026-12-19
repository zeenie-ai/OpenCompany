# AI Employee (`ai_employee`)

| Field | Value |
|------|-------|
| **Category** | specialized_agents |
| **Plugin** | [`server/nodes/agent/ai_employee/__init__.py`](../../../server/nodes/agent/ai_employee/__init__.py) -> [`_specialized.py::SpecializedAgentBase.execute_op`](../../../server/nodes/agent/_specialized.py) (dispatch via `BaseNode.execute()`) |
| **Team lead** | **yes** -- `input-teammates` handle enabled (`team_lead_agent_handles()`) |
| **Tests** | [Shared agent behavior](../../../server/tests/nodes/test_specialized_agents.py), [a new hire's graph](../../../server/tests/services/employees/test_team_recipe.py), [nested teams](../../../server/tests/services/agent_instances/test_nested_team.py) and [managed Talk, job admission and specialist assignment](../../../server/tests/services/employees/test_team_plan_admission.py) |

## Purpose

A new Home hire is built as the editor builds an AI Employee team: this node
is its AI Employee, fed by its trigger(s) (an app or schedule trigger and
Talk's chat trigger, or a chat hire's one chat trigger), with an Orchestrator
on its Team input. It answers through Reply in Chat or an app reply's
approval gate. The hire records no team plan, so it runs as an AI Employee
built in the editor runs. The same node type can serve as a nested manager
under an Orchestrator. In an employee hired with a version 3 team plan, the
Chat Employee uses this node to converse with the owner, assign work to its
Orchestrator and review the outer task; the admitted role and reporting
lines determine which tools its instance receives. In recipe v2 the AI
Employee is the job lead identified by the Talk contact's
`input-employee-team`.

## Staffing and assignment

The AI Employee and its Orchestrator each own their Context, instructions,
Task Manager and Task Completed trigger, made by the editor's bundle
(`agent_additions` in `services/employee_team_connection.py`). The AI
Employee's Skills node holds the owner's library skills plus
`team-delegation`. A new hire's AI Employee follows `employee_handoff_prompt`
(`services/agent_role.py`): a `[handoff]` input is the new message or event
that started the run, and a request that needs work goes to its Orchestrator
with the Orchestrator's spawn tool. For an app event or a schedule tick it
waits with `wait_for_agents` in the same turn, reads the submitted task,
accepts it or requests changes, and replies. For the owner's Talk message,
in a generation started with `lead_reply_version`, it tells the owner what
it started and ends the turn; that turn holds no `wait_for_agents`. The
submitted work then starts a turn of its own (a `[task_review]` input), and
the answer of that turn is what the run of its Task Completed trigger
returns and Reply in Chat posts
([A lead that answers first](../../agent_teams.md#a-lead-that-answers-first)).
Greetings, thanks and status questions it answers itself. With no
team lead among its teammates the handoff text is empty, and it delegates as
any lead does. The Orchestrator and nested managers assign work to connected reports
and review each returned submission. In a version 3 team, Chat's board
displays its assignment to the Orchestrator and only the outer submission
returns to Chat for review and the user-facing answer.
[Managed team workflow](../../employee_teams.md)

Only a new hire's AI Employee carries the employee's job, routine, rules and
owner profile in its System Message. A member AI Employee (a manager) gets
"Your responsibility is: {responsibility}." and no prompt.

## Behaviour

The lead uses the shared `SpecializedAgentParams` schema. Its
`tool_description` describes its role when a parent lead delegates to it.
See **[Orchestrator Agent](./orchestrator_agent.md)** for the teammate
expansion details, and **[Generic Specialized Agent Pattern](./_pattern.md)**
for the shared contract.

## Edge cases

- Same as `orchestrator_agent`: non-agent teammates are rejected by topology
  validation; durable assignments use the root-wide concurrency coordinator.
- Wired straight to a trigger, with teammates and no employee job (the
  editor's AI Employee example, and every new Home hire), it is the one lead
  of its generation: each firing queues its own handoff, read by a turn of
  its own and answered from the run that read it, and it keeps its
  transcript between firings until Reset. The handoff of a Talk message
  carries its chat run, so that turn streams its answer and honours Stop and
  the spend limit. The turn that reports returned work carries none: its
  answer is posted whole, as a second message. The chat's Clear does not
  clear that transcript.
  [Agent Teams](../../agent_teams.md#identities-and-isolation)
- A run that starts at one of its teammates (the Orchestrator's own Task
  Completed, say) does not run it or its replies: a team edge is never main
  flow.
- It answers first only when the generation's whole graph allows it: a team
  lead on its Team input, exactly one Task Completed trigger wired into it
  with no filter, that trigger stopping whatever Talk's trigger stops, and
  Reply in Chat after it. Otherwise, and in a generation started before
  2026-12-19, it waits for its team in every turn.
- A result is reported in Talk only. An app's sender gets what the app's own
  run answered.

## Related

- **Pattern doc**: [`_pattern.md`](./_pattern.md)
- **Sibling team lead**: [`orchestratorAgent`](./orchestrator_agent.md)
- **Architecture**: [Agent Teams](../../agent_teams.md)
