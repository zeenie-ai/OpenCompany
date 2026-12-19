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
const NAME_BOX = 'Name of the new key';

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
    fireEvent.change(await screen.findByLabelText(NAME_BOX), { target: { value: '  Claude  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));

    expect(await screen.findByText(KEY)).toBeInTheDocument();
    expect(screen.getByText(`Authorization: Bearer ${KEY}`)).toBeInTheDocument();
    expect(sent('create_mcp_access_key')).toEqual([{ name: 'Claude' }]);
    expect(screen.getByLabelText(NAME_BOX)).toHaveValue('');
    // The new key takes focus: the button that made it is disabled again.
    const shown = screen.getByRole('group', { name: /Copy it now: it can’t be shown again/ });
    expect(shown).toHaveFocus();

    const listed = await screen.findByRole('list', { name: 'Access keys' });
    expect(within(listed).getByText('Claude')).toBeInTheDocument();
    expect(within(listed).getByText(/Not used yet/)).toBeInTheDocument();
    expect(within(listed).queryByText(KEY)).not.toBeInTheDocument();
  });

  it('says why a key could not be made, in the server’s words', async () => {
    refusal = 'You already have a key named Claude. Give this one another name.';
    renderPanel();
    fireEvent.change(await screen.findByLabelText(NAME_BOX), { target: { value: 'Claude' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));
    expect(await screen.findByRole('alert')).toHaveTextContent(refusal);
    // What they typed stays, to change and send again.
    expect(screen.getByLabelText(NAME_BOX)).toHaveValue('Claude');
  });

  it('says so plainly when making a key got no answer, and reads the list again', async () => {
    renderPanel();
    fireEvent.change(await screen.findByLabelText(NAME_BOX), { target: { value: 'Claude' } });
    const reads = sent('list_mcp_access_keys').length;
    socket.sendRequest.mockImplementation(async (type: string) => {
      if (type === 'create_mcp_access_key') throw new Error('Request timeout: create_mcp_access_key');
      return { success: true, keys, path: '/mcp' };
    });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('The key couldn’t be made. Try again.');
    // The request may have made a key all the same: the list would show it.
    await waitFor(() => expect(sent('list_mcp_access_keys').length).toBeGreaterThan(reads));
  });

  it('removes a key only after the owner confirms', async () => {
    keys = [CLAUDE];
    renderPanel();
    const row = await screen.findByRole('button', { name: 'Remove the key Claude' });
    row.focus();
    fireEvent.click(row);
    const dialog = await screen.findByRole('alertdialog');
    expect(within(dialog).getByText('Remove the key Claude?')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Keep it' }));
    expect(sent('delete_mcp_access_key')).toEqual([]);
    // Focus goes back to where it was.
    await waitFor(() => expect(screen.getByRole('button', { name: 'Remove the key Claude' })).toHaveFocus());

    fireEvent.click(screen.getByRole('button', { name: 'Remove the key Claude' }));
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(sent('delete_mcp_access_key')).toEqual([{ id: 'mk_1' }]));
    expect(await screen.findByText('No keys yet. Nothing can connect until you make one.')).toBeInTheDocument();
    // The row and its button are gone: the name box has focus.
    await waitFor(() => expect(screen.getByLabelText(NAME_BOX)).toHaveFocus());
  });

  it('takes a new key off the screen when that key is removed', async () => {
    renderPanel();
    fireEvent.change(await screen.findByLabelText(NAME_BOX), { target: { value: 'Claude' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make key' }));
    expect(await screen.findByText(KEY)).toBeInTheDocument();
    fireEvent.click(await screen.findByRole('button', { name: 'Remove the key Claude' }));
    fireEvent.click(within(await screen.findByRole('alertdialog')).getByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(screen.queryByText(KEY)).not.toBeInTheDocument());
  });

  it('says when the keys can’t be read, and never shows an empty list for that', async () => {
    socket.sendRequest.mockRejectedValue(new Error('Request timeout: list_mcp_access_keys'));
    renderPanel();
    expect(await screen.findByText('The MCP server’s keys can’t be read right now.')).toBeInTheDocument();
    expect(screen.queryByText(/No keys yet/)).not.toBeInTheDocument();
  });

  it('copies a value, and says when the page can’t', async () => {
    renderPanel();
    const copy = await screen.findByRole('button', { name: 'Copy server address' });
    // A page not served over https has no clipboard to write to.
    fireEvent.click(copy);
    expect(await screen.findByRole('alert')).toHaveTextContent('This page can’t copy it for you. Select the text and copy it yourself.');

    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } });
    fireEvent.click(copy);
    expect(await screen.findByRole('button', { name: 'server address copied' })).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/mcp`);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
