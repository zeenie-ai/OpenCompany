/**
 * An editor-team hire's task board on their page: what the AI Employee handed
 * its Orchestrator, and what that handed the specialists, each task under the
 * one it was assigned from (server services/employees/work_progress.py
 * `team_tasks`). Read-only.
 *
 * One pill like the employee's work pill (EmployeeWork's WorkPanel): the
 * board's most pressing state and how many tasks are finished, opening to the
 * list. Each task's state is a dot beside neutral words, as the editor's Task
 * Manager panel marks one (StatePill's StateMark). It shows while a reply is
 * under way too, because the team works while the Talk turn is open.
 */

import { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { StateMark, type StateMarkProps } from '@/components/parameterPanel/StatePill';
import { Button } from '@/components/ui/button';
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from '@/components/ui/collapsible';
import { cn } from '@/lib/utils';
import { useEmployeeTeamTasksQuery } from '../data/employees';
import type { StatusTone } from '../data/presentation';
import type { TeamTask } from '../data/schemas';
import { REFRESH_BUTTON, STEP_LABELS } from './workSteps';

/** Colour only where work is under way or wants someone: running pulses,
 *  queued is next, reviewing waits on its assigner, failed needs attention.
 *  A finished task is an ink tick; the rest are grey. */
const TONE: Partial<Record<string, StatusTone>> = { running: 'working', queued: 'ready', reviewing: 'waiting', failed: 'attention' };

function markOf(status: string): StateMarkProps {
  return { tone: TONE[status] ?? 'paused', pulse: status === 'running', done: status === 'done' };
}

/** The pill's mark: the first of these any task is in. */
const PRESSING = ['running', 'reviewing', 'failed', 'queued', 'stopping', 'waiting', 'done'];

function TaskList({ tasks, under, label }: { tasks: TeamTask[]; under: Map<string, TeamTask[]>; label?: string }) {
  return (
    <ol aria-label={label} className="m-0 flex list-none flex-col gap-0.5 p-0">
      {tasks.map((task) => {
        const children = under.get(task.id) ?? [];
        return (
          <li key={task.id} className="flex min-w-0 flex-col gap-0.5">
            <div className={cn('flex min-h-6 items-center gap-2', task.status === 'running' && 'text-fg-default')}>
              <StateMark {...markOf(task.status)} />
              <span className="min-w-0 truncate">{task.label}</span>
              <span className="shrink-0">
                {task.member ? `${task.member} · ` : ''}
                {STEP_LABELS[task.outcome ?? task.status] ?? 'Waiting'}
              </span>
            </div>
            {children.length > 0 && (
              <div className="ml-1.5 border-l border-border-default pl-3">
                <TaskList tasks={children} under={under} />
              </div>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function TeamTasks({ workflowId }: { workflowId: string }) {
  const tasks = useEmployeeTeamTasksQuery(workflowId);
  const [open, setOpen] = useState(false);
  const board = tasks.data;
  const refresh = (
    <Button variant="quiet" size="sm" onClick={() => void tasks.refetch()} className={REFRESH_BUTTON}>
      Refresh tasks
    </Button>
  );
  if (!board?.steps.length) {
    return tasks.isError && !board ? (
      <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
        <span>The team’s tasks are unavailable.</span>
        {refresh}
      </div>
    ) : null;
  }
  // A task whose parent is not on the board (an older one past the limit)
  // stands at the top.
  const ids = new Set(board.steps.map((task) => task.id));
  const under = new Map<string, TeamTask[]>();
  const roots: TeamTask[] = [];
  for (const task of board.steps) {
    if (task.parent_id && ids.has(task.parent_id)) under.set(task.parent_id, [...(under.get(task.parent_id) ?? []), task]);
    else roots.push(task);
  }
  const count = board.steps.length;
  const finished = board.steps.filter((task) => task.status === 'done').length;
  const statuses = new Set<string>(board.steps.map((task) => task.status));
  const pressing = PRESSING.find((status) => statuses.has(status)) ?? 'cancelled';
  return (
    <div className="flex max-w-full flex-col items-center gap-1.5 self-center">
      <Collapsible asChild open={open} onOpenChange={setOpen}>
        <section
          aria-label="Team tasks"
          className="flex max-w-full flex-col overflow-hidden rounded-card border border-border-default bg-bg-panel"
        >
          <CollapsibleTrigger className={cn('flex max-w-full items-center gap-2 pr-2.5 pl-3 text-left text-xs font-medium text-fg-default hover:bg-bg-hover focus-visible:-outline-offset-2', open ? 'min-h-8.5 py-1' : 'h-8.5')}>
            <StateMark {...markOf(pressing)} />
            <span className="min-w-0 truncate">Team tasks</span>
            <span className="shrink-0 text-fg-muted tabular-nums">{finished}/{count}{board.truncated ? '+' : ''}</span>
            <ChevronDown
              aria-hidden
              strokeWidth={2.2}
              className={cn('size-3 shrink-0 text-fg-muted transition-transform duration-(--dur-default) motion-reduce:transition-none', open && 'rotate-180')}
            />
          </CollapsibleTrigger>
          <CollapsibleContent>
            <div className="flex max-h-40 flex-col gap-1 overflow-y-auto border-t border-border-default px-3 pt-2 pb-2.5 text-xs text-fg-muted">
              <p className="m-0">{finished} of {count}{board.truncated ? ' shown' : ''} tasks finished</p>
              <TaskList tasks={roots} under={under} label="Tasks" />
              {board.truncated && <p className="m-0">Showing the open tasks first, then the newest.</p>}
            </div>
          </CollapsibleContent>
        </section>
      </Collapsible>
      {tasks.isError && (
        <div className="flex flex-wrap items-center gap-2">
          <p className="m-0 text-xs text-fg-muted">Couldn’t refresh the team’s tasks. Showing the last update.</p>
          {refresh}
        </div>
      )}
    </div>
  );
}
