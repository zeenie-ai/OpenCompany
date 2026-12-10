import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useState } from 'react';

const listeners = new Map<string, Set<(data: unknown) => void>>();
const actions = {
  sendRequest: vi.fn(),
  isReady: true,
  addEventListener: (type: string, listener: (data: unknown) => void) => {
    const set = listeners.get(type) ?? new Set();
    set.add(listener);
    listeners.set(type, set);
    return () => { set.delete(listener); };
  },
};
/** A broadcast from the server, as WebSocketContext hands it to listeners. */
function emit(type: string, data: unknown) {
  act(() => {
    for (const listener of listeners.get(type) ?? []) listener(data);
  });
}
vi.mock('@/contexts/WebSocketContext', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/contexts/WebSocketContext')>()),
  useWebSocketActions: () => actions,
}));

import { EmployeeWork } from '../EmployeeWork';
import { employeeDetailKey } from '../../data/employees';
import { parseEmployee, parseEmployeeDetail } from '../../data/schemas';
import { emptyRun } from '@/lib/agui/reduceRun';
import { resetChatRunStore, useChatRunStore } from '@/stores/chatRunStore';
import { useNodeStatusStore } from '@/stores/nodeStatusStore';

let cache: QueryClient;
const now = new Date().toISOString();
const progress = {
  state: 'running', message: 'Research is gathering information for your request.',
  started_at: '2026-10-06T08:57:00.000Z', updated_at: '2026-10-06T08:58:30.000Z',
  steps: [
    { id: 'task-1', label: 'Gather information', member: 'Research', status: 'running' },
    { id: 'task-2', label: 'Check appointments', member: 'Appointments', status: 'done' },
    { id: 'task-3', label: 'Check the result', member: 'Maya', status: 'waiting' },
  ],
};

function show(extra: Record<string, unknown> = {}) {
  const employee = parseEmployee({ workflow_id: 'w1', name: 'Maya', status: 'working', has_team: true })!;
  const detail = parseEmployeeDetail({ ...employee, work_progress: progress, ...extra })!;
  cache.setQueryData(employeeDetailKey('w1'), detail);
  actions.sendRequest.mockResolvedValue({ success: true, employee: detail });
  return render(<QueryClientProvider client={cache}><EmployeeWork employee={employee} /></QueryClientProvider>);
}

beforeEach(() => {
  listeners.clear();
  actions.isReady = true;
  actions.sendRequest.mockReset();
  resetChatRunStore();
  useNodeStatusStore.setState({ allStatuses: {} });
  cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  progress.started_at = new Date(Date.now() - 180_000).toISOString();
  progress.updated_at = new Date(Date.now() - 90_000).toISOString();
});

afterEach(() => { cache.clear(); vi.useRealTimers(); });

/** The pill, and the detail it opens to. */
const pill = () => screen.getByRole('region', { name: 'Employee work progress' });
const openPill = () => fireEvent.click(pill().querySelector('button')!);

describe('employee live work', () => {
  it('reads detailed progress even when the employee already exists in the team list', async () => {
    show();
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledWith('get_employee', { workflow_id: 'w1' }));
    const panel = pill();
    // One pill, never a card: what is going on, the steps finished and how long.
    expect(panel).not.toHaveTextContent('Live work');
    expect(panel.querySelector('button')).toHaveClass('h-8.5');
    expect(panel).toHaveTextContent('Research is gathering information');
    expect(panel).toHaveTextContent(/1\/3 · 3m \d+s/);
    expect(panel).not.toHaveTextContent('Research · In progress');
    openPill();
    expect(panel).toHaveTextContent('Research · In progress');
    expect(panel).toHaveTextContent('Appointments · Finished');
    expect(panel).toHaveTextContent('1 of 3 steps finished');
    expect(panel).toHaveTextContent(/Elapsed 3m \d+s/);
    expect(panel).toHaveTextContent(/Last activity 1m \d+s ago/);
    expect(panel).toHaveTextContent('This is taking longer');
  });

  it('shows an approval wait without labelling it as a slow task or retrying delivery', () => {
    show({ work_progress: { ...progress, state: 'waiting', message: 'Their result is waiting for you to approve.' },
      job_progress: { request_id: 'job-1', state: 'waiting_for_approval', message: 'Their result is ready for you to check before sending.' } });
    expect(pill()).toHaveTextContent('waiting for you to approve');
    openPill();
    expect(screen.queryByText(/This is taking longer/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /retry/i })).not.toBeInTheDocument();
    expect(actions.sendRequest.mock.calls.every(([type]) => type === 'get_employee')).toBe(true);
  });

  it('shows a single blocked-work notice and distinguishes the reviewed assignment from its closed children', () => {
    const status = { request_id: 'job-1', state: 'failed', message: "Work blocked. Read Chat's reply in the original conversation." };
    show({ work_progress: { ...progress, ...status, steps: [
      { id: 'outer', label: 'Find recent reels', member: 'Orchestrator', status: 'cancelled', outcome: 'reviewed_blocker' },
      { id: 'first', label: 'Search reels', member: 'Scout', status: 'cancelled', outcome: 'parent_closed' },
      { id: 'retry', label: 'Check search results', member: 'Scout', status: 'cancelled', outcome: 'parent_closed' },
    ] }, job_progress: status });
    openPill();
    expect(screen.getAllByText(status.message)).toHaveLength(1);
    expect(pill()).toHaveTextContent('3 steps');
    expect(pill()).not.toHaveTextContent('0 of 3 steps finished');
    expect(pill()).toHaveTextContent('Orchestrator · Blocked at review');
    expect(screen.getAllByText('Scout · Closed with parent task')).toHaveLength(2);
  });

  it('keeps review recovery controls beside one status', () => {
    const status = { request_id: 'job-1', state: 'review_blocked', message: 'The assigning employee needs another review turn.' };
    show({ work_progress: { ...progress, ...status, state: 'waiting' }, job_progress: status });
    openPill();
    expect(screen.getAllByText(status.message)).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Retry review' })).toBeEnabled();
  });

  it('shows stale activity as last known when disconnected and preserves it through reconnect', async () => {
    actions.isReady = false;
    const view = show();
    expect(screen.getByText(/Last known activity/)).toBeInTheDocument();
    expect(screen.getByText(/Connection lost/)).toBeInTheDocument();
    openPill();
    expect(screen.queryByText(/This is taking longer/)).not.toBeInTheDocument();
    expect(actions.sendRequest).not.toHaveBeenCalled();
    actions.isReady = true;
    view.rerender(<QueryClientProvider client={cache}><EmployeeWork employee={parseEmployee({ workflow_id: 'w1', name: 'Maya' })!} /></QueryClientProvider>);
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledTimes(1));
    expect(pill()).toBeInTheDocument();
    expect(screen.queryByText(/Connection lost/)).not.toBeInTheDocument();
  });

  it('retains the last update and offers refresh when progress cannot be loaded', async () => {
    show();
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledTimes(1));
    actions.sendRequest.mockRejectedValue(new Error('internal execution error'));
    await act(async () => { await cache.invalidateQueries({ queryKey: employeeDetailKey('w1'), exact: true }); });
    expect(await screen.findByText(/Couldn’t refresh progress/)).toBeInTheDocument();
    // A neutral outline: a refresh borrows no action colour.
    const refresh = screen.getByRole('button', { name: 'Refresh progress' });
    expect(refresh).toHaveClass('border-border-default', 'text-fg-default');
    expect(refresh.className).not.toMatch(/action-/);
    expect(screen.queryByText('internal execution error')).not.toBeInTheDocument();
    openPill();
    expect(screen.getByText('Gather information')).toBeInTheDocument();
  });

  it('says progress is unavailable when there is none to show and it cannot be read', async () => {
    show({ work_progress: null });
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledTimes(1));
    actions.sendRequest.mockRejectedValue(new Error('internal execution error'));
    await act(async () => { await cache.invalidateQueries({ queryKey: employeeDetailKey('w1'), exact: true }); });
    expect(await screen.findByText('Work progress is unavailable.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Refresh progress' }).className).not.toMatch(/action-/);
  });

  it('leaves a reply under way to the chat, and shows their own work again once it ends', () => {
    const run = { ...emptyRun('r1', 'w1'), state: 'running' as const, startedAt: now,
      steps: [{ stepId: 'search', name: 'Searching the web', state: 'running' as const }] };
    useChatRunStore.getState().upsertRun(run);
    show();
    expect(screen.queryByRole('region', { name: 'Employee work progress' })).not.toBeInTheDocument();
    expect(screen.queryByText('Searching the web')).not.toBeInTheDocument();
    act(() => useChatRunStore.getState().upsertRun({ ...run, seq: 2, state: 'finished' }));
    expect(screen.getByRole('region', { name: 'Employee work progress' })).toHaveTextContent('Research is gathering information');
  });

  it('keeps employee progress isolated when switching conversations', async () => {
    const a = parseEmployee({ workflow_id: 'w1', name: 'Maya' })!;
    const b = parseEmployee({ workflow_id: 'w2', name: 'Arjun' })!;
    cache.setQueryData(employeeDetailKey('w1'), parseEmployeeDetail({ ...a, work_progress: progress }));
    actions.sendRequest.mockImplementation(async (_type, data) => ({ success: true, employee: { ...(data.workflow_id === 'w1' ? a : b), work_progress: data.workflow_id === 'w1' ? progress : null } }));
    function Switch() {
      const [employee, setEmployee] = useState(a);
      return <><button onClick={() => setEmployee(b)}>Switch employee</button><EmployeeWork key={employee.workflow_id} employee={employee} /></>;
    }
    render(<QueryClientProvider client={cache}><Switch /></QueryClientProvider>);
    openPill();
    expect(screen.getByText('Gather information')).toBeInTheDocument();
    act(() => screen.getByRole('button', { name: 'Switch employee' }).click());
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledWith('get_employee', { workflow_id: 'w2' }));
    expect(screen.queryByText('Gather information')).not.toBeInTheDocument();
  });

  it('shows no earlier finished job while a new reply is under way', () => {
    useChatRunStore.getState().upsertRun({ ...emptyRun('new-reply', 'w1'), state: 'running', startedAt: now,
      steps: [{ stepId: 'new-search', name: 'Searching for today’s news', state: 'running' }] });
    show({ work_progress: { ...progress, state: 'done', message: 'The work is finished.' } });
    expect(screen.queryByRole('region', { name: 'Employee work progress' })).not.toBeInTheDocument();
    expect(screen.queryByText('The work is finished.')).not.toBeInTheDocument();
    expect(screen.queryByText('Preparing your reply.')).not.toBeInTheDocument();
    expect(screen.queryByText('Searching for today’s news')).not.toBeInTheDocument();
  });

  it('shows a live milestone of the job on screen, and the saved progress again once that run submits', () => {
    show({ job_progress: { request_id: 'job-1', state: 'running', message: 'Working on your request.' } });
    const live = { workflow_id: 'w1', job_id: 'job-1', agent_run_id: 'run-1', timestamp: now };
    // Another job's milestone, and another employee's, change nothing.
    emit('employee_work_progress', { ...live, job_id: 'job-2', milestone: 'waiting', message: 'Scout' });
    emit('employee_work_progress', { ...live, workflow_id: 'w2', milestone: 'waiting', message: 'Scout' });
    expect(pill()).toHaveTextContent('Research is gathering information');
    emit('employee_work_progress', { ...live, milestone: 'waiting', message: 'Scout' });
    expect(pill()).toHaveTextContent('Waiting for Scout.');
    expect(pill()).not.toHaveTextContent('Research is gathering information');
    // An older milestone that arrives late does not replace a newer one.
    emit('employee_work_progress', { ...live, milestone: 'running', timestamp: '2026-10-06T08:00:00.000Z' });
    expect(pill()).toHaveTextContent('Waiting for Scout.');
    emit('employee_work_progress', { ...live, milestone: 'submitted' });
    expect(pill()).toHaveTextContent('Research is gathering information');
  });

  it('offers refresh for an unavailable snapshot without leaking backend errors', () => {
    show({ work_progress: { state: 'unavailable', message: 'Work progress could not be loaded. Try refreshing.' } });
    expect(screen.getByRole('button', { name: 'Refresh progress' })).toHaveClass('border-border-default', 'text-fg-default');
    openPill();
    expect(screen.queryByText(/This is taking longer/)).not.toBeInTheDocument();
  });
});

describe('an editor-team hire’s task board', () => {
  const step = (id: string, label: string, member: string, status: string, extra: Record<string, unknown> = {}) => ({
    id, label, member, status, node_id: null, started_at: null, updated_at: null, parent_id: null, ...extra,
  });
  const board = {
    success: true, generation: 2, truncated: false,
    steps: [
      step('task:outer', 'Build a weather app', 'Orchestrator', 'running'),
      step('task:child', 'Find a forecast API', 'Research assistant', 'done', { parent_id: 'task:outer', outcome: 'auto_accepted' }),
      step('task:next', 'Write the summary', 'Orchestrator', 'queued'),
    ],
  };
  const boardReads = () => actions.sendRequest.mock.calls.filter(([type]) => type === 'get_employee_team_tasks').length;
  const region = () => screen.findByRole('region', { name: 'Team tasks' });
  /** What the server answers `get_employee_team_tasks` with now. */
  let answer: unknown;

  /** The team list leaves `editor_team` out; the detail says it. */
  function showTeam(first: unknown = board) {
    answer = first;
    const employee = parseEmployee({ workflow_id: 'w1', name: 'Maya', status: 'working', has_team: true })!;
    const detail = parseEmployeeDetail({ ...employee, editor_team: true, work_progress: progress })!;
    cache.setQueryData(employeeDetailKey('w1'), detail);
    actions.sendRequest.mockImplementation(async (type: string) => {
      if (type !== 'get_employee_team_tasks') return { success: true, employee: detail };
      if (answer instanceof Error) throw answer;
      return answer;
    });
    return render(<QueryClientProvider client={cache}><EmployeeWork employee={employee} /></QueryClientProvider>);
  }

  it('lists the tasks under the task each came from, while a reply is under way', async () => {
    useChatRunStore.getState().upsertRun({ ...emptyRun('r1', 'w1'), state: 'running', startedAt: now });
    showTeam();
    const tasks = await region();
    expect(actions.sendRequest).toHaveBeenCalledWith('get_employee_team_tasks', { workflow_id: 'w1' });
    // The reply's own work is the chat's; the team's board stays.
    expect(screen.queryByRole('region', { name: 'Employee work progress' })).not.toBeInTheDocument();
    expect(tasks).toHaveTextContent('Team tasks');
    expect(tasks).toHaveTextContent('1/3');
    fireEvent.click(within(tasks).getByRole('button'));
    expect(tasks).toHaveTextContent('1 of 3 tasks finished');
    const outer = within(tasks).getByText('Build a weather app').closest('li')!;
    expect(within(outer).getByText('Find a forecast API')).toBeInTheDocument();
    expect(within(outer).getByText('Research assistant · Accepted automatically')).toBeInTheDocument();
    expect(within(outer).queryByText('Write the summary')).not.toBeInTheDocument();
    expect(within(tasks).getAllByText('Orchestrator · In progress')).toHaveLength(1);
    expect(within(tasks).getByText('Orchestrator · Queued')).toBeInTheDocument();
  });

  it('reads an open board again every 5 s and stops once every task is done', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    showTeam();
    await region();
    expect(boardReads()).toBe(1);
    answer = { ...board, steps: board.steps.map((task) => ({ ...task, status: 'done' })) };
    await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
    expect(boardReads()).toBe(2);
    await act(async () => { await vi.advanceTimersByTimeAsync(20_000); });
    expect(boardReads()).toBe(2);
  });

  it('shows no board, and asks for none, for an employee whose work is jobs', async () => {
    show();
    await waitFor(() => expect(actions.sendRequest).toHaveBeenCalledWith('get_employee', { workflow_id: 'w1' }));
    expect(screen.queryByRole('region', { name: 'Team tasks' })).not.toBeInTheDocument();
    expect(boardReads()).toBe(0);
  });

  it('shows nothing before the team has a task', async () => {
    showTeam({ success: true, generation: 2, truncated: false, steps: [] });
    await waitFor(() => expect(boardReads()).toBe(1));
    expect(screen.queryByRole('region', { name: 'Team tasks' })).not.toBeInTheDocument();
  });

  it('offers a neutral Refresh, without the server’s words, when the board cannot be read', async () => {
    showTeam(new Error('internal execution error'));
    expect(await screen.findByText('The team’s tasks are unavailable.')).toBeInTheDocument();
    const refresh = screen.getByRole('button', { name: 'Refresh tasks' });
    expect(refresh).toHaveClass('border-border-default', 'text-fg-default');
    expect(refresh.className).not.toMatch(/action-/);
    expect(screen.queryByText('internal execution error')).not.toBeInTheDocument();
  });
});
