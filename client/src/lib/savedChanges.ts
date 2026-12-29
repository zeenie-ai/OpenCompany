/**
 * Putting an editor change into a started workflow.
 *
 * A started workflow runs the copy of its graph and node settings captured
 * at Start, so a change saved in the editor reaches it only when the server
 * applies it (Safe Apply: work in flight finishes on the old setup, and the
 * chat and the agents' conversations stay). The editor asks for that itself:
 * after Apply All on a running workflow (`applySavedChanges`), and on Resume
 * for what was edited while paused (`resume_workflow`'s `apply_saved`). Both
 * answers go through `savedChangesNotice` for the toast.
 */

import type { SavedChangesResult } from '@/contexts/WebSocketContext';

type SendRequest = <T = any>(type: string, data?: Record<string, any>, timeoutMs?: number) => Promise<T>;

interface ApplyReply {
  success?: boolean;
  error?: string;
  activation_state?: string;
  validation_issues?: unknown;
}

/** Apply what is saved to the running workflow when it differs from what
 *  runs. Null when there was nothing to apply. */
export async function applySavedChanges(sendRequest: SendRequest, workflowId: string, timeoutMs: number): Promise<SavedChangesResult | null> {
  let reply: ApplyReply | undefined;
  try {
    reply = await sendRequest<ApplyReply>(
      'apply_employee_changes',
      { workflow_id: workflowId, idempotency_key: crypto.randomUUID(), if_changed: true },
      timeoutMs,
    );
  } catch (error) {
    return { state: 'failed', error: error instanceof Error ? error.message : 'apply_failed' };
  }
  if (reply?.success === false) {
    return { state: 'failed', error: reply.error || 'apply_failed', validation_issues: reply.validation_issues };
  }
  if (reply?.activation_state === 'unchanged') return null;
  return { state: reply?.activation_state === 'waiting' || reply?.activation_state === 'starting' ? 'waiting' : 'applied' };
}

function firstIssue(issues: unknown): string {
  const issue = Array.isArray(issues) ? issues[0] : null;
  const message = issue && typeof issue === 'object' ? (issue as { message?: unknown }).message : null;
  return typeof message === 'string' && message ? ` ${message}` : '';
}

/** What to tell the owner about one apply. */
export function savedChangesNotice(result: SavedChangesResult): { tone: 'success' | 'info' | 'error'; text: string } {
  if (result.state === 'applied') return { tone: 'success', text: 'Your saved changes now apply to the running workflow.' };
  if (result.state === 'waiting') return { tone: 'info', text: 'Saved. The changes apply when the current work finishes.' };
  if (result.error === 'invalid_changes') {
    return { tone: 'error', text: `Saved, but not applied: the workflow has a problem to fix first.${firstIssue(result.validation_issues)}` };
  }
  if (result.error === 'conflict') {
    return { tone: 'error', text: 'Saved, but not applied: another change is still being applied. Try again in a moment.' };
  }
  return { tone: 'error', text: 'Saved, but not applied. The running workflow keeps its previous setup.' };
}
