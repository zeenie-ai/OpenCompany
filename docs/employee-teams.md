# Hire an employee and review their team's work

Each new hire creates one workflow. You talk to the **Chat Employee**. When
you ask it to do work, it hands the request to the **Orchestrator** and tells
you straight away that the work has started, so you can keep writing. The
Orchestrator gives each part to the team member whose tools fit it and
reviews what comes back. When the work is done, the Chat Employee checks the
Orchestrator's result and sends it to you as a second message. Greetings,
clarifying questions, and requests for status get an answer straight away.

An employee you started with an earlier version answers only when the work
is done. To get the earlier reply, reset it and start it again; a reset
clears its chat and what it remembers.

An employee that starts its work from an app, such as a new email or
WhatsApp message, or on a schedule, uses the same Chat Employee for that work
and for your messages. It answers the app's sender through the app, under
your approval rule, and answers you in Talk. For work that an app message or
a schedule starts, it waits for the result and answers once.

## Choose who reports to whom

1. Open **Hire** in Home or choose **File → Hire an employee** in the editor.
2. In **Their team**, review the Chat Employee and the Orchestrator. You can add
   up to two more roles. Give each a name and responsibility. Choose
   **AI Employee** for a role that will manage another worker and
   **Specialist** for a role that will carry out its own assignment.
3. Use **Reports to** to choose each role's manager: the Orchestrator, or an
   AI Employee role that reports to the Orchestrator. Check the reporting
   lines shown above the role fields, then confirm the hire to save that
   structure.

For example, a research team can have the following reporting lines. A team
is at most this deep: three levels below the Chat Employee.

```text
Chat Employee
└── Orchestrator
    └── Research manager
        └── Research specialist
```

## Follow an assignment

Suppose you ask this team to verify three claims for a report. On the
employee's page in Home, **Team tasks** lists the team's tasks while they
work: who has each one and where it stands, with the tasks a manager handed
out listed under its own. In the editor, open each assigner's **Task
Manager** on the canvas to see the corresponding work.

| Whose board | Assignment | Who reviews the submission |
| --- | --- | --- |
| Chat Employee | Orchestrator prepares the verified report | Chat Employee |
| Orchestrator | Research manager verifies the claims | Orchestrator |
| Research manager | Research specialist gathers evidence | Research manager |

When the specialist submits the evidence, the research manager reviews it and
can request changes on that same task. After accepting the evidence, the
manager submits its findings to the Orchestrator. The Orchestrator then submits
its reviewed report to the Chat Employee, which accepts it or requests a
revision and sends you the result once it has accepted it. While a revision
is being made you hear nothing more; the result follows when the revised
work is back.

If no one on the team can do part of the work, the Orchestrator does it with
its own tools when it can, or says which ability is missing. The Chat
Employee tells you what could not be done and why, and you can add the
missing role (see below). A message that arrives while the Chat Employee is
working, such as a new email, waits for a reply of its own. You can send
another message in Talk while the team works.

For research through treg, a specialist can read the full saved search page
in its workspace, even when the preview shows only one record. It can check
dates and view counts across that page and report zero matches when none
qualify. Reading the saved page is free. Fetching additional pages from the
provider is a separate call.

Work that arrives through an app keeps its original destination and approval
rule.

## Configure completion triggers

A new hire comes with a **Task Completed** trigger for the Chat Employee, the
Orchestrator and each AI Employee role, connected to that employee's **Task**
input. This trigger receives submissions and failures for work that employee
assigned. Its filters can narrow the match by task ID, worker name, or status.
For separate success and error actions, give each trigger its own status
filter. The editor flags overlapping filters on the same employee. A
standalone trigger feeding a dashboard or another automation continues to
receive events that match its filters.

The Chat Employee's own trigger is also how a finished result reaches you in
Talk: it starts the Chat Employee's review, and **Reply in Chat** posts the
answer. Keep one such trigger on the Chat Employee, with no filter. With a
second one, or a filter on it, the Chat Employee goes back to answering only
when the work is done.

## Add a role after hiring

Ask the Chat Employee to add a role and name the employee it should report
to: the Orchestrator, or an AI Employee role that reports to it. A new AI
Employee role goes directly under the Orchestrator. If **Ask first** is
enabled, review the requested change in **Access** and choose **Allow and
add**; with Ask first off, your request saves the change directly. A change to
the Chat Employee's own tools or skills always asks you first. Taking back
access you approved for a new role also stops that role and its tools. You can
also add a worker in the editor by selecting its intended manager first.
Choose **Apply** to activate the saved team for future work. In-flight
assignments finish with the team that received them. If the employee
reported a missing capability, send a fresh request after Apply.

## Employees hired earlier

An employee hired before the current version keeps its saved team and works
as it did. When you ask its Chat Employee for work, it opens a task on its own
Task Manager board, assigns it to the Orchestrator and lets you know the work
has started; the reviewed answer arrives later. Work that arrives through an
app or on a schedule goes straight to its Orchestrator.

![Managed delegation from Chat through the Orchestrator and nested workers](diagrams/managed-delegation-flow.svg)

[Open the editable Mermaid source](diagrams/managed-delegation-flow.mmd).

After committing child work, a manager on such a team checkpoints its turn
and releases its execution slot. It does not keep polling Task Manager while
the worker runs. The durable inbox wakes the immediate manager for a matching
submission, failure or decision request on a child task. If the manager
escalates a blocker, the owner's reply resumes Chat on the original task and
Chat routes its answer to the requester. Small progress milestones stream
while a turn is active; the database-backed work status remains the durable
view while the manager is waiting or a viewer reconnects. Mid-turn decision
handling is available to checkpoint-capable native and Pi workers. Other
adapters keep their existing turn boundary and are reviewed after their
current execution completes.

If a specialist needs an approval it cannot obtain, it can submit what it
found and explain which step it could not take. Its manager can close the
assignment with that reason. Chat reviews the Orchestrator's report and tells
you what remains undone. The task board retains the evidence. A review retry
asks the assigning employee to decide what to do with the saved result.

In Home, expand the work status to see which assignment was **Blocked at
review**. A step marked **Closed with parent task** ended when its manager's
assignment closed.

Chat posts the answer in the branch where you made the request. If another
chat turn is running, the answer waits for that turn to finish. If you cleared
the conversation, open the original assignment on Chat's board and look for
**Chat Employee’s final answer** in its details.

Earlier hires keep their saved reporting lines. A workflow with a separate
Talk agent connected to a team lead continues to use that route.
