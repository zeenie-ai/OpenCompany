/**
 * One employee's usage: what it cost, the model tokens it used and the tasks
 * it finished.
 *
 * One component for both modes, counted two ways. The Usage button on an
 * employee's page (Home's header, the editor's toolbar) counts from the
 * employee's last Reset this month, so a Reset starts these figures over as
 * it starts the employee's chat over (`period="sinceReset"`, the default).
 * The cost panel (Home's Settings > Billing and Dev's Settings panel) opens an
 * employee's row to the whole month, Resets included, so its figures add up
 * to what was spent (`period="month"`).
 *
 * The cost and tokens are the cost panel's own figures (`get_workflow_costs`,
 * hooks/useUsageQueries.ts), so the two always agree; the tasks come from
 * `get_employee_usage {workflow_id}`. An employee with nothing booked shows
 * $0.00 and 0 tokens. A figure that can't be read shows a dash, never a zero.
 */

import { Skeleton } from '@/components/ui/skeleton';
import { useEmployeeUsageQuery, useWorkflowCostsQuery } from '@/hooks/useUsageQueries';
import { monthDay, usd } from '@/lib/format';

function Figure({ label, value, loading }: { label: string; value: string | null; loading: boolean }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className="m-0 truncate text-base font-semibold text-fg-default tabular-nums">
        {loading ? <Skeleton className="h-6 w-14" /> : (value ?? '—')}
      </dd>
    </div>
  );
}

export type UsagePeriod = 'sinceReset' | 'month';

export function EmployeeUsage({ workflowId, period = 'sinceReset' }: { workflowId: string; period?: UsagePeriod }) {
  const costs = useWorkflowCostsQuery();
  const tasks = useEmployeeUsageQuery(workflowId);
  // No row means nothing was booked for this employee this month.
  const row = costs.data?.workflows.find((workflow) => workflow.workflowId === workflowId);
  const month = period === 'month';
  // The tasks reply names the Reset even when nothing was booked since it.
  const resetOn = month ? null : (tasks.data?.resetOn ?? row?.resetOn ?? null);
  const since = costs.data?.since ?? tasks.data?.since;
  const cost = (month ? row?.totalCost : row?.costSinceReset) ?? 0;
  const tokens = (month ? row?.totalTokens : row?.tokensSinceReset) ?? 0;
  const done = tasks.data ? (month ? tasks.data.tasksThisMonth : tasks.data.tasksSinceReset) : null;

  return (
    <div className="flex flex-col gap-2">
      <dl aria-label={resetOn ? 'Usage since the reset' : 'Usage this month'} className="m-0 grid grid-cols-3 gap-3">
        <Figure label="Cost" value={costs.data ? usd(cost) : null} loading={costs.isPending} />
        <Figure label="Tokens" value={costs.data ? tokens.toLocaleString() : null} loading={costs.isPending} />
        <Figure label="Tasks done" value={done === null ? null : done.toLocaleString()} loading={tasks.isPending} />
      </dl>
      {resetOn ? (
        <p className="m-0 text-xs text-fg-muted">Since the reset on {monthDay(resetOn)}. The cost is an estimate.</p>
      ) : (
        since && <p className="m-0 text-xs text-fg-muted">Since {monthDay(since)}. The cost is an estimate.</p>
      )}
    </div>
  );
}

export default EmployeeUsage;
