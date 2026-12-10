/**
 * The team, as TanStack queries: the list (`list_employees`), one
 * employee's detail (`get_employee`) and an editor-team hire's task board
 * (`get_employee_team_tasks`). All go through the stable
 * `useWebSocketActions()`, so Home never re-renders on a console line.
 *
 * `useEmployeeLifecycle()` keeps the cache current from broadcasts. The Home
 * shell mounts it, and in Dev mode the editor's Workspace dock does, for the
 * open workflow's summary:
 * - `employee_lifecycle` hired / updated refresh the server queries (the
 *   detail and the task board). Event summaries may already be out of date,
 *   so they never replace cached rows.
 *   Confirmed removals prune the cache and refresh the remaining team.
 * - `workflow_lifecycle` created / renamed / imported mean a workflow
 *   (every workflow is an employee) appeared or changed name: the list is
 *   refetched, debounced so a burst costs one request.
 * Each of these also reads this month's usage again (`invalidateUsage`):
 * a finished run, a rename and a removal change the costs and task counts.
 * CloudEvents duplicates are dropped by (source, id).
 */

import { useEffect } from 'react';
import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { useWebSocketActions } from '@/contexts/WebSocketContext';
import { invalidateUsage } from '@/hooks/useUsageQueries';
import { makeDebouncedInvalidator } from '@/lib/debouncedInvalidate';
import { useNodeStatusStore } from '@/stores/nodeStatusStore';
import {
  parseEmployeeDetail,
  parseEmployees,
  parseTeamTaskBoard,
  type EmployeeDetail,
  type EmployeeSummary,
  type TeamTaskBoard,
} from './schemas';
import { EMPLOYEES_QUERY_KEY, employeeDetailKey, employeeTeamTasksKey, removeEmployee } from './employeeCache';

export { EMPLOYEES_QUERY_KEY, employeeDetailKey, employeeTeamTasksKey, removeEmployee } from './employeeCache';

const LIST_INVALIDATE_DEBOUNCE_MS = 300;
export const invalidateEmployees = makeDebouncedInvalidator(EMPLOYEES_QUERY_KEY, LIST_INVALIDATE_DEBOUNCE_MS, true);


/** Dev builds only: `?fixture=employees` shows the handoff's sample team. */
function fixtureTeamRequested(): boolean {
  return import.meta.env.DEV && typeof window !== 'undefined' && /[?&]fixture=employees\b/.test(window.location.search);
}

export function useEmployeesQuery() {
  const { sendRequest, isReady } = useWebSocketActions();
  const fixture = fixtureTeamRequested();
  return useQuery<EmployeeSummary[], Error>({
    queryKey: EMPLOYEES_QUERY_KEY,
    queryFn: async () => {
      if (import.meta.env.DEV && fixture) return (await import('./fixtures')).fixtureEmployees();
      const response = await sendRequest<{ success?: boolean; employees?: unknown; error?: string }>('list_employees', {});
      if (response?.success === false) throw new Error(response.error || 'Could not load your team');
      return parseEmployees(response?.employees);
    },
    enabled: isReady || fixture,
    staleTime: 30_000,
    // Nothing reads the list in Dev; re-entry must reconcile even a warm
    // cache whose removal broadcasts arrived while it had no reader.
    refetchOnMount: 'always',
  });
}

export function useEmployeeDetailQuery(workflowId: string | null, options: { live?: boolean } = {}) {
  const { sendRequest, isReady } = useWebSocketActions();
  const cache = useQueryClient();
  const live = options.live === true;
  useEffect(() => {
    if (!live || !isReady || !workflowId) return;
    // A burst of tool/phase broadcasts costs at most one detail read every
    // three seconds. Polling below also catches durable task transitions and
    // deliveries that do not emit a node-status event.
    let timer: ReturnType<typeof setTimeout> | undefined;
    const off = useNodeStatusStore.subscribe((state, previous) => {
      if (state.allStatuses[workflowId] === previous.allStatuses[workflowId] || timer !== undefined) return;
      timer = setTimeout(() => {
        timer = undefined;
        void cache.invalidateQueries({ queryKey: employeeDetailKey(workflowId), exact: true });
      }, 3000);
    });
    return () => {
      off();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [cache, isReady, live, workflowId]);
  return useQuery<EmployeeDetail | null, Error>({
    queryKey: employeeDetailKey(workflowId ?? ''),
    queryFn: async () => {
      const response = await sendRequest<{ success?: boolean; employee?: unknown; error?: string }>('get_employee', {
        workflow_id: workflowId,
      });
      if (response?.success === false) {
        if (response.error === 'not_found') return null;
        throw new Error(response.error || 'Could not load this employee');
      }
      return parseEmployeeDetail(response?.employee);
    },
    enabled: isReady && Boolean(workflowId),
    // Live observers must reconcile immediately when the socket becomes
    // ready again, even when the retained snapshot is only seconds old.
    staleTime: live ? 0 : 30_000,
    refetchOnMount: 'always',
    refetchInterval: !live || !isReady ? false : (query) => {
      if (query.state.data === null) return false;
      const progress = query.state.data?.work_progress;
      return progress && !['idle', 'done', 'failed', 'cancelled'].includes(progress.state) ? 5000 : 15000;
    },
  });
}

/** A task the team has not finished yet. */
const OPEN_TASK = new Set(['queued', 'running', 'waiting', 'reviewing', 'stopping']);

/** An editor-team hire's task board, read again every 5 s while a task is
 *  open; `employee_lifecycle` (refreshEmployee) wakes it when work starts. */
export function useEmployeeTeamTasksQuery(workflowId: string) {
  const { sendRequest, isReady } = useWebSocketActions();
  return useQuery<TeamTaskBoard | null, Error>({
    queryKey: employeeTeamTasksKey(workflowId),
    queryFn: async () => {
      const response = await sendRequest<{ success?: boolean; error?: string }>('get_employee_team_tasks', {
        workflow_id: workflowId,
      });
      if (response?.success === false) {
        if (response.error === 'not_found') return null;
        throw new Error(response.error || 'Could not load the team’s tasks');
      }
      return parseTeamTaskBoard(response);
    },
    enabled: isReady && Boolean(workflowId),
    staleTime: 0,
    refetchOnMount: 'always',
    refetchInterval: !isReady ? false : (query) =>
      query.state.data?.steps.some((step) => OPEN_TASK.has(step.status)) ? 5000 : false,
  });
}

// ----- broadcasts -----

interface LifecycleEnvelope {
  specversion?: string;
  id?: string;
  source?: string;
  type?: string;
  subject?: string | null;
  data?: { workflow_id?: string; revision?: number; employee?: unknown } | null;
}

const SEEN_LIMIT = 256;
const seen = new Set<string>();

/** True the first time a (source, id) pair is seen. Bounded. */
function firstSighting(event: LifecycleEnvelope): boolean {
  if (!event.id || !event.source) return true;
  const key = `${event.source} ${event.id}`;
  if (seen.has(key)) return false;
  seen.add(key);
  if (seen.size > SEEN_LIMIT) {
    const oldest = seen.values().next().value;
    if (oldest !== undefined) seen.delete(oldest);
  }
  return true;
}

/** Test-only: forget the (source, id) pairs seen so far. */
export function resetSeenEmployeeEvents(): void {
  seen.clear();
}

/** Read the current database state after a mutation or lifecycle signal. */
export function refreshEmployee(queryClient: QueryClient, workflowId: string): void {
  void queryClient.invalidateQueries({ queryKey: employeeDetailKey(workflowId), exact: true });
  void queryClient.invalidateQueries({ queryKey: employeeTeamTasksKey(workflowId), exact: true });
  invalidateEmployees(queryClient);
}

/** Apply one `employee_lifecycle` envelope to the cache. Exported for tests. */
export function applyEmployeeLifecycle(queryClient: QueryClient, event: LifecycleEnvelope): void {
  if (!event || event.specversion !== '1.0' || !firstSighting(event)) return;
  const type = event.type ?? '';
  const workflowId = event.data?.workflow_id ?? event.subject ?? '';
  if (!workflowId) return;
  invalidateUsage(queryClient);
  if (type.endsWith('.removed')) {
    removeEmployee(queryClient, workflowId);
    return;
  }
  if (type.endsWith('.hired') || type.endsWith('.updated')) refreshEmployee(queryClient, workflowId);
}

/** Apply one `workflow_lifecycle` envelope to the team list. Exported for tests. */
export function applyWorkflowLifecycle(queryClient: QueryClient, event: LifecycleEnvelope): void {
  const type = event?.type ?? '';
  const workflowId = event?.subject ?? '';
  if (type.endsWith('.deleted') && workflowId) {
    removeEmployee(queryClient, workflowId);
    invalidateUsage(queryClient);
  } else if (['.created', '.renamed', '.imported'].some((stage) => type.endsWith(stage))) {
    if (workflowId) refreshEmployee(queryClient, workflowId);
    else invalidateEmployees(queryClient);
    invalidateUsage(queryClient);
  }
}

export function useEmployeeLifecycle(): void {
  const queryClient = useQueryClient();
  const { addEventListener } = useWebSocketActions();
  useEffect(() => {
    const offEmployees = addEventListener('employee_lifecycle', (data) => applyEmployeeLifecycle(queryClient, data));
    const offWorkflows = addEventListener('workflow_lifecycle', (data) => applyWorkflowLifecycle(queryClient, data));
    return () => {
      offEmployees();
      offWorkflows();
    };
  }, [addEventListener, queryClient]);
}
