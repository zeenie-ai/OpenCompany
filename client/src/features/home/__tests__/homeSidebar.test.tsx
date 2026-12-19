import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';

vi.mock('@/contexts/WebSocketContext', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/contexts/WebSocketContext')>()),
  useWebSocketActions: () => ({ isReady: false, sendRequest: vi.fn(), addEventListener: () => () => {} }),
}));
vi.mock('@/services/workflowApi', () => ({
  workflowApi: { deleteWorkflow: vi.fn(), saveWorkflow: vi.fn(), getWorkflow: vi.fn(), getAllWorkflows: vi.fn() },
}));
vi.mock('@/components/brand/Logo', () => ({ OcLogo: () => null }));
vi.mock('../data/profile', () => ({ useOwnerSettings: () => ({ data: { profile_full_name: 'Owner' } }) }));
// No account sign-in here (the desktop app's): the profile row reads the owner's settings.
vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => ({ account: null }) }));
vi.mock('../ui/pillToast', () => ({ pillToast: vi.fn() }));

import { normalizeWorkflowControlStatus } from '@/contexts/WebSocketContext';
import { ThemeProvider } from '@/contexts/ThemeContext';
import { WORKFLOW_COSTS_QUERY_KEY } from '@/hooks/useUsageQueries';
import { monthDay } from '@/lib/format';
import { queryClient } from '@/lib/queryClient';
import { workflowApi } from '@/services/workflowApi';
import { useAppStore } from '@/store/useAppStore';
import { useNodeStatusStore } from '@/stores/nodeStatusStore';
import { EMPLOYEES_QUERY_KEY } from '../data/employeeCache';
import { parseEmployee } from '../data/schemas';
import { getDefaultEmployeeAvatar } from '../data/avatars';
import { HomeSidebar } from '../sidebar/HomeSidebar';
import { useHomeStore } from '../state/homeStore';
import { pillToast } from '../ui/pillToast';
import { installWaapiStub } from '@/test/waapi';

function mountSidebar() {
  return render(
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <HomeSidebar />
      </QueryClientProvider>
    </ThemeProvider>,
  );
}

function confirmDelete() {
  fireEvent.click(screen.getByRole('button', { name: 'Delete Maya' }));
  const dialog = screen.getByRole('alertdialog', { name: 'Delete Maya?' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Delete' }));
  return dialog;
}

beforeEach(() => {
  queryClient.clear();
  vi.mocked(workflowApi.deleteWorkflow).mockReset().mockResolvedValue(true);
  vi.mocked(workflowApi.saveWorkflow).mockReset();
  vi.mocked(pillToast).mockClear();
  useAppStore.setState({ currentWorkflow: null, hasUnsavedChanges: false, selectedNode: null, workflowUIStates: {} });
  useHomeStore.setState({
    sidebarOpen: true,
    view: { kind: 'employee', workflowId: 'b' },
    workspaceFor: 'b',
    hireNotice: null,
    glow: null,
  });
  queryClient.setQueryData(EMPLOYEES_QUERY_KEY, [
    parseEmployee({ workflow_id: 'a', name: 'Maya', role: 'Receptionist' })!,
    parseEmployee({ workflow_id: 'b', name: 'Theo', role: 'Researcher' })!,
  ]);
});

afterEach(() => {
  queryClient.clear();
  vi.restoreAllMocks();
});

describe('HomeSidebar portraits', () => {
  it('assigns stable cats to hired and editor employees, with uploaded photos taking priority', async () => {
    const hired = parseEmployee({ workflow_id: 'a', name: 'Maya', role: 'Receptionist', derived: false })!;
    const derived = parseEmployee({ workflow_id: 'b', name: 'Theo', role: 'Researcher', derived: true })!;
    queryClient.setQueryData(EMPLOYEES_QUERY_KEY, [hired, derived]);
    const { container } = mountSidebar();
    const portrait = (id: string) => container.querySelector(`[data-employee-row="${id}"] img`);
    expect(portrait('a')).toHaveAttribute('src', getDefaultEmployeeAvatar('a'));
    expect(portrait('b')).toHaveAttribute('src', getDefaultEmployeeAvatar('b'));
    act(() => {
      queryClient.setQueryData(EMPLOYEES_QUERY_KEY, [
        { ...hired, name: 'Renamed employee', role: 'New role' },
        { ...derived, photo_url: '/custom.png' },
      ]);
    });
    await waitFor(() => expect(portrait('b')).toHaveAttribute('src', '/custom.png'));
    expect(portrait('a')).toHaveAttribute('src', getDefaultEmployeeAvatar('a'));
  });
});

describe('HomeSidebar cost', () => {
  const row = (container: HTMLElement, id: string) => container.querySelector(`[data-employee-row="${id}"]`) as HTMLElement;

  it('shows what each employee cost this month beside their role', () => {
    queryClient.setQueryData(WORKFLOW_COSTS_QUERY_KEY, {
      since: '2026-11-01',
      totalCost: 4.5,
      workflows: [
        { workflowId: 'a', name: 'Maya', totalCost: 4.5, totalTokens: 1000, resetOn: null, costSinceReset: 4.5, tokensSinceReset: 1000 },
      ],
    });

    const { container } = mountSidebar();

    expect(row(container, 'a')).toHaveTextContent('Receptionist · This month: $4.50');
    // Nothing booked for Theo this month.
    expect(row(container, 'b')).toHaveTextContent('Researcher · This month: $0.00');
  });

  it('shows what an employee Reset this month cost since the reset', () => {
    queryClient.setQueryData(WORKFLOW_COSTS_QUERY_KEY, {
      since: '2026-11-01',
      totalCost: 4.5,
      workflows: [
        { workflowId: 'a', name: 'Maya', totalCost: 4.5, totalTokens: 1000, resetOn: '2026-11-12', costSinceReset: 1.25, tokensSinceReset: 200 },
      ],
    });

    const { container } = mountSidebar();

    expect(row(container, 'a')).toHaveTextContent(`Receptionist · Since the reset on ${monthDay('2026-11-12')}: $1.25`);
  });

  it('leaves the cost out while it can’t be read', () => {
    const { container } = mountSidebar();

    expect(row(container, 'a')).toHaveTextContent(/Receptionist$/);
  });
});

describe('HomeSidebar employee deletion', () => {
  it('offers a separate delete button and cancellation never selects or deletes the employee', () => {
    mountSidebar();
    const button = screen.getByRole('button', { name: 'Delete Maya' });
    expect(button.parentElement?.closest('button')).toBeNull();
    fireEvent.click(button);
    expect(useHomeStore.getState().view).toEqual({ kind: 'employee', workflowId: 'b' });
    fireEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Cancel' }));
    expect(workflowApi.deleteWorkflow).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Delete Maya' })).toBeInTheDocument();
    expect(useHomeStore.getState().view).toEqual({ kind: 'employee', workflowId: 'b' });
  });

  it('shows the delete button in neutral colours, revealed on hover or focus', () => {
    mountSidebar();
    const button = screen.getByRole('button', { name: 'Delete Maya' });
    // Not the stop tint: the dialog's Delete is the destructive step.
    expect(button).toHaveClass('text-fg-muted', 'hover:bg-bg-hover', 'hover:text-fg-default');
    expect(button.className).not.toMatch(/action-/);
    expect(button).toHaveClass('[@media(hover:hover)]:opacity-0', 'group-hover:opacity-100', 'group-focus-within:opacity-100');
  });

  it('deletes the selected employee through the store and returns to hiring without creating a replacement', async () => {
    useHomeStore.setState({ view: { kind: 'employee', workflowId: 'a' }, workspaceFor: 'a' });
    mountSidebar();
    confirmDelete();
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Delete Maya' })).not.toBeInTheDocument());
    expect(workflowApi.deleteWorkflow).toHaveBeenCalledWith('a');
    expect(workflowApi.saveWorkflow).not.toHaveBeenCalled();
    expect(useHomeStore.getState().view).toEqual({ kind: 'hire' });
    expect(useHomeStore.getState().workspaceFor).toBeNull();
    expect(screen.getByRole('button', { name: 'Delete Theo' })).toBeInTheDocument();
  });

  it('closes the dialog, folds the row away, then deletes and says so', async () => {
    const waapi = installWaapiStub();
    try {
      mountSidebar();
      confirmDelete();
      expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
      const fold = waapi.calls.find((call) => call.target.contains(screen.getByRole('button', { name: 'Delete Maya' })));
      expect(fold?.keyframes).toEqual([
        expect.objectContaining({ opacity: 1, overflow: 'hidden' }),
        expect.objectContaining({ opacity: 0, height: '0px', transform: 'translateX(-12px)' }),
      ]);
      expect(fold?.options).toMatchObject({ duration: 320, fill: 'forwards' });
      expect(workflowApi.deleteWorkflow).not.toHaveBeenCalled();
      await act(async () => { fold!.animation.finish(); });
      await waitFor(() => expect(pillToast).toHaveBeenCalledWith('Maya was deleted'));
      expect(workflowApi.deleteWorkflow).toHaveBeenCalledTimes(1);
    } finally {
      waapi.restore();
    }
  });

  it('sends only one delete while one is pending', async () => {
    let finish!: (success: boolean) => void;
    vi.mocked(workflowApi.deleteWorkflow).mockReturnValue(new Promise((resolve) => { finish = resolve; }));
    mountSidebar();
    confirmDelete();
    await waitFor(() => expect(workflowApi.deleteWorkflow).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('button', { name: 'Delete Maya' })).toBeDisabled();
    await act(async () => { finish(true); });
    expect(workflowApi.deleteWorkflow).toHaveBeenCalledTimes(1);
    expect(useHomeStore.getState().view).toEqual({ kind: 'employee', workflowId: 'b' });
  });

  it('brings the row back on failure, shows an error, and allows retry', async () => {
    const waapi = installWaapiStub();
    try {
      vi.mocked(workflowApi.deleteWorkflow).mockResolvedValueOnce(false).mockResolvedValueOnce(true);
      vi.spyOn(console, 'error').mockImplementation(() => {});
      mountSidebar();
      confirmDelete();
      const fold = waapi.calls.find((call) => call.target.contains(screen.getByRole('button', { name: 'Delete Maya' })))!;
      await act(async () => { fold.animation.finish(); });
      await waitFor(() => expect(pillToast).toHaveBeenCalledWith('Couldn’t delete Maya. Try again.', { tone: 'error' }));
      expect(fold.animation.playState).toBe('idle');
      expect(useHomeStore.getState().view).toEqual({ kind: 'employee', workflowId: 'b' });
      expect(queryClient.getQueryData<Array<{ workflow_id: string }>>(EMPLOYEES_QUERY_KEY)?.map((employee) => employee.workflow_id)).toEqual(['a', 'b']);
      await waitFor(() => expect(screen.getByRole('button', { name: 'Delete Maya' })).toBeEnabled());
      confirmDelete();
      const retry = waapi.calls.filter((call) => call.target.contains(screen.getByRole('button', { name: 'Delete Maya' }))).at(-1)!;
      await act(async () => { retry.animation.finish(); });
      await waitFor(() => expect(pillToast).toHaveBeenCalledWith('Maya was deleted'));
      expect(workflowApi.deleteWorkflow).toHaveBeenCalledTimes(2);
    } finally {
      waapi.restore();
    }
  });
});

describe('HomeSidebar status pip', () => {
  afterEach(() => {
    useNodeStatusStore.setState({ allStatuses: {} });
  });

  it('pulses only while a running employee is answering', () => {
    queryClient.setQueryData(EMPLOYEES_QUERY_KEY, [
      parseEmployee({
        workflow_id: 'a',
        name: 'Maya',
        role: 'Receptionist',
        status: 'working',
        watch_node_ids: ['a:aiAgent:1'],
        control: normalizeWorkflowControlStatus({ state: 'running' }, 'a'),
      })!,
    ]);
    const { container } = mountSidebar();
    expect(container.querySelector('[data-pip="on"]')).toBeNull();
    act(() => {
      useNodeStatusStore.setState({ allStatuses: { a: { 'a:aiAgent:1': { status: 'executing' } } } });
    });
    expect(container.querySelector('[data-pip="on"]')).not.toBeNull();
    act(() => {
      useNodeStatusStore.setState({ allStatuses: { a: { 'a:aiAgent:1': { status: 'success' } } } });
    });
    expect(container.querySelector('[data-pip="on"]')).toBeNull();
  });
});
