/**
 * lib/savedChanges: the editor asks the server to apply what is saved to a
 * running workflow only when it differs, and says how that went.
 */

import { describe, expect, it, vi } from 'vitest';
import { applySavedChanges, savedChangesNotice } from '../savedChanges';

const TIMEOUT = 1234;

describe('applySavedChanges', () => {
  it('asks for an apply only if something changed', async () => {
    const sendRequest = vi.fn().mockResolvedValue({ success: true, activation_state: 'running' });
    await expect(applySavedChanges(sendRequest, '7', TIMEOUT)).resolves.toEqual({ state: 'applied' });
    expect(sendRequest).toHaveBeenCalledWith(
      'apply_employee_changes',
      { workflow_id: '7', idempotency_key: expect.any(String), if_changed: true },
      TIMEOUT,
    );
  });

  it('is null when what runs is already what is saved', async () => {
    const sendRequest = vi.fn().mockResolvedValue({ success: true, activation_state: 'unchanged' });
    await expect(applySavedChanges(sendRequest, '7', TIMEOUT)).resolves.toBeNull();
  });

  it.each(['waiting', 'starting'])('waits for work in flight (%s)', async (activation_state) => {
    const sendRequest = vi.fn().mockResolvedValue({ success: true, activation_state });
    await expect(applySavedChanges(sendRequest, '7', TIMEOUT)).resolves.toEqual({ state: 'waiting' });
  });

  it('reports a refusal with its reason', async () => {
    const issues = [{ message: 'The workflow has no trigger.' }];
    const sendRequest = vi.fn().mockResolvedValue({ success: false, error: 'invalid_changes', validation_issues: issues });
    await expect(applySavedChanges(sendRequest, '7', TIMEOUT)).resolves.toEqual({
      state: 'failed', error: 'invalid_changes', validation_issues: issues,
    });
  });

  it('reports a request that never got an answer', async () => {
    const sendRequest = vi.fn().mockRejectedValue(new Error('Request timeout'));
    await expect(applySavedChanges(sendRequest, '7', TIMEOUT)).resolves.toEqual({ state: 'failed', error: 'Request timeout' });
  });
});

describe('savedChangesNotice', () => {
  it('says when the changes apply', () => {
    expect(savedChangesNotice({ state: 'applied' })).toEqual({
      tone: 'success', text: 'Your saved changes now apply to the running workflow.',
    });
    expect(savedChangesNotice({ state: 'waiting' })).toEqual({
      tone: 'info', text: 'Saved. The changes apply when the current work finishes.',
    });
  });

  it('names the problem that keeps a change from applying', () => {
    expect(savedChangesNotice({ state: 'failed', error: 'invalid_changes', validation_issues: [{ message: 'The workflow has no trigger.' }] })).toEqual({
      tone: 'error', text: 'Saved, but not applied: the workflow has a problem to fix first. The workflow has no trigger.',
    });
    expect(savedChangesNotice({ state: 'failed', error: 'conflict' }).text).toBe(
      'Saved, but not applied: another change is still being applied. Try again in a moment.',
    );
    expect(savedChangesNotice({ state: 'failed', error: 'apply_failed' })).toEqual({
      tone: 'error', text: 'Saved, but not applied. The running workflow keeps its previous setup.',
    });
  });
});
