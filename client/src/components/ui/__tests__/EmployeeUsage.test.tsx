/**
 * One employee's usage, shown by the Usage button in both modes (counted
 * from the employee's last Reset this month) and by an employee's row in the
 * cost panel (the whole month): the cost panel's own cost and tokens, the
 * employee's finished tasks, a zero for an employee with nothing booked, and
 * a dash for a figure that can't be read.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const socket = vi.hoisted(() => ({ sendRequest: vi.fn(), isReady: true }));

vi.mock('@/contexts/WebSocketContext', () => ({
  useWebSocketActions: () => socket,
}));

import { monthDay } from '@/lib/format';
import { EmployeeUsage, type UsagePeriod } from '../EmployeeUsage';

const COSTS = {
  success: true,
  since: '2026-11-01',
  total_cost: 3.25,
  workflows: [{ workflow_id: 'wf_1', name: 'Mira', total_cost: 3.25, total_tokens: 52000 }],
};

let replies: Record<string, unknown>;

async function renderUsage(workflowId: string, { period, label = 'Usage this month' }: { period?: UsagePeriod; label?: string } = {}) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <EmployeeUsage workflowId={workflowId} period={period} />
    </QueryClientProvider>,
  );
  return within(await screen.findByLabelText(label));
}

/** Mira was Reset on Nov 12: $0.75, 9,000 tokens and 2 tasks since, of the month's $3.25, 52,000 and 5. */
function resetOnTheTwelfth() {
  replies.get_workflow_costs = {
    ...COSTS,
    workflows: [{ ...COSTS.workflows[0], reset_on: '2026-11-12', cost_since_reset: 0.75, tokens_since_reset: 9000 }],
  };
  replies.get_employee_usage = { success: true, tasks_this_month: 5, since: '2026-11-01', reset_on: '2026-11-12', tasks_since_reset: 2 };
}

/** The figure under a label: "Cost", "Tokens" or "Tasks done". */
function figure(usage: ReturnType<typeof within>, label: string): HTMLElement {
  return usage.getByText(label).nextElementSibling as HTMLElement;
}

beforeEach(() => {
  replies = {
    get_workflow_costs: COSTS,
    get_employee_usage: { success: true, tasks_this_month: 5, since: '2026-11-01' },
  };
  socket.sendRequest.mockReset().mockImplementation(async (type: string) => replies[type]);
});

describe('EmployeeUsage', () => {
  it('shows the employee’s cost, tokens and finished tasks this month', async () => {
    const usage = await renderUsage('wf_1');

    expect(await usage.findByText('$3.25')).toBeInTheDocument();
    expect(figure(usage, 'Tokens')).toHaveTextContent((52000).toLocaleString());
    expect(await usage.findByText('5')).toBeInTheDocument();
    expect(screen.getByText(`Since ${monthDay('2026-11-01')}. The cost is an estimate.`)).toBeInTheDocument();
    expect(socket.sendRequest).toHaveBeenCalledWith('get_employee_usage', { workflow_id: 'wf_1' });
  });

  it('shows zero for an employee with nothing booked this month', async () => {
    replies.get_employee_usage = { success: true, tasks_this_month: 0, since: '2026-11-01' };

    const usage = await renderUsage('wf_2');

    expect(await usage.findByText('$0.00')).toBeInTheDocument();
    expect(figure(usage, 'Tokens')).toHaveTextContent(/^0$/);
    await waitFor(() => expect(figure(usage, 'Tasks done')).toHaveTextContent(/^0$/));
  });

  it('shows a dash for a figure that can’t be read', async () => {
    replies.get_employee_usage = { success: false, error: 'not_found' };

    const usage = await renderUsage('wf_1');

    expect(await usage.findByText('$3.25')).toBeInTheDocument();
    expect(await usage.findByText('—')).toBeInTheDocument();
    expect(figure(usage, 'Tasks done')).toHaveTextContent('—');
  });

  it('counts from the employee’s last Reset this month', async () => {
    resetOnTheTwelfth();

    const usage = await renderUsage('wf_1', { label: 'Usage since the reset' });

    expect(await usage.findByText('$0.75')).toBeInTheDocument();
    expect(figure(usage, 'Tokens')).toHaveTextContent((9000).toLocaleString());
    expect(figure(usage, 'Tasks done')).toHaveTextContent(/^2$/);
    expect(screen.getByText(`Since the reset on ${monthDay('2026-11-12')}. The cost is an estimate.`)).toBeInTheDocument();
  });

  it('counts the whole month when asked for the month, Reset or not', async () => {
    resetOnTheTwelfth();

    const usage = await renderUsage('wf_1', { period: 'month' });

    expect(await usage.findByText('$3.25')).toBeInTheDocument();
    expect(figure(usage, 'Tokens')).toHaveTextContent((52000).toLocaleString());
    await waitFor(() => expect(figure(usage, 'Tasks done')).toHaveTextContent(/^5$/));
    expect(screen.getByText(`Since ${monthDay('2026-11-01')}. The cost is an estimate.`)).toBeInTheDocument();
  });
});
