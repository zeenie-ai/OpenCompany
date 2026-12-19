/**
 * The MCP server panel, shared by Home's Settings and Dev's: the server's
 * address, the owner's access keys, a new key shown once, and a key removed
 * only after the owner confirms.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

const socket = vi.hoisted(() => ({ sendRequest: vi.fn(), isReady: true }));

vi.mock('@/contexts/WebSocketContext', () => ({
  useWebSocketActions: () => socket,
}));

import { McpAccessPanel } from '../McpAccessPanel';

type Wire = Record<string, unknown>;

const CLAUDE = { id: 'mk_1', name: 'Claude', shown: 'ock_a1B2c3', created_at: '2026-12-01T09:00:00+00:00', last_used_at: null };
const KEY = 'ock_a1B2c3-the-rest-of-the-key';

/** The keys the server holds; the commands below read and change them. */
let keys: Wire[];
let refusal: string | null;

function renderPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <McpAccessPanel />
    </QueryClientProvider>,
  );
}

function sent(type: string): Wire[] {
  return socket.sendRequest.mock.calls.filter(([kind]) => kind === type).map(([, data]) => data as Wire);
}

beforeEach(() => {
  keys = [];
  refusal = null;
  socket.sendRequest.mockReset().mockImplementation(async (type: string, data: Wire) => {
    switch (type) {
      case 'list_mcp_access_keys':
        return { success: true, keys, path: '/mcp' };
      case 'create_mcp_access_key': {
        if (refusal) return { success: false, error: 'refused', detail: refusal };
        const entry = { ...CLAUDE, name: String(data.name) };
        keys = [...keys, entry];
        return { success: true, key: KEY, entry };
      }
      case 'delete_mcp_access_key':
        keys = keys.filter((key) => key.id !== data.id);
        return { success: true };
      default:
        return { success: true };
    }
  });
});

describe('McpAccessPanel', () => {
  it('shows the address to give an app, and that nothing connects without a key', async () => {
    renderPanel();
    expect(await screen.findByText(`${window.location.origin}/mcp`)).toBeInTheDocument();
    expect(screen.getByText('No keys yet. Nothing can connect until you make one.')).toBeInTheDocument();
    // On this computer's own address, only apps on this computer reach it.
    expect(screen.getByText(/This address works for apps on this computer/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Make key' })).toBeDisabled();
  });

  it('makes a key, shows it once and lists it without the key', async () => {
    renderPanel();
    fireEvent.change(await screen.findByLabelText('New key'), { target: { value: '  Claude  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));

    expect(await screen.findByText(KEY)).toBeInTheDocument();
    expect(screen.getByText(`Authorization: Bearer ${KEY}`)).toBeInTheDocument();
    expect(screen.getByText(/Copy it now: it can’t be shown again/)).toBeInTheDocument();
    expect(sent('create_mcp_access_key')).toEqual([{ name: 'Claude' }]);
    expect(screen.getByLabelText('New key')).toHaveValue('');

    const listed = await screen.findByRole('list', { name: 'Access keys' });
    expect(within(listed).getByText('Claude')).toBeInTheDocument();
    expect(within(listed).getByText(/Not used yet/)).toBeInTheDocument();
    expect(within(listed).queryByText(KEY)).not.toBeInTheDocument();
  });

  it('says why a key could not be made, in the server’s words', async () => {
    refusal = 'You already have a key named Claude. Give this one another name.';
    renderPanel();
    fireEvent.change(await screen.findByLabelText('New key'), { target: { value: 'Claude' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(refusal);
    // What they typed stays, to change and send again.
    expect(screen.getByLabelText('New key')).toHaveValue('Claude');
  });

  it('removes a key only after the owner confirms', async () => {
    keys = [CLAUDE];
    renderPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Remove the key Claude' }));
    const dialog = await screen.findByRole('alertdialog');
    expect(within(dialog).getByText('Remove the key Claude?')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep it' }));
    expect(sent('delete_mcp_access_key')).toEqual([]);

    fireEvent.click(screen.getByRole('button', { name: 'Remove the key Claude' }));
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(sent('delete_mcp_access_key')).toEqual([{ id: 'mk_1' }]));
    expect(await screen.findByText('No keys yet. Nothing can connect until you make one.')).toBeInTheDocument();
  });
});
