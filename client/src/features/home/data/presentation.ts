/**
 * How an employee looks and what its main button does, from its summary.
 *
 * A table over server-decided fields: the server owns `status`, the task
 * text, `needs_ai` and the control capabilities; this only
 * picks labels, colours and the primary action from them. It derives no new
 * rules. Two inputs are live: `answering`, one of the employee's nodes is
 * executing right now (data/liveTask `useAnswering`), and the Workspace's
 * `takenOver`, the owner has their screen (workspace/takeover).
 *
 * The pill, first match wins:
 *
 * | State                                   | Pill (status tone)      |
 * |-----------------------------------------|-------------------------|
 * | waitingForOwner > 0 or browser_request  | Needs you (waiting)     |
 * | Start pressed, or control starting       | Starting… (ready)      |
 * | control resuming                         | Resuming… (ready)      |
 * | working and answering                    | Working (working, pulses) |
 * | working (running, idle)                  | Ready (ready)          |
 * | ready (never started, or reset)          | Not started (paused)   |
 * | paused                                   | Stopped (paused)       |
 * | attention                                | Needs attention        |
 *
 * | Server state | Primary action                                       |
 * |--------------|------------------------------------------------------|
 * | working      | Pause                                                |
 * | ready        | Connect AI / Start                                   |
 * | paused       | Resume                                               |
 * | attention    | Resume when possible; after a failure Start again (the server resets first); else Open in Dev mode |
 *
 * An app that is not connected never holds Start: the employee asks for it
 * in the chat when a tool needs it (features/chat/approval).
 *
 * Whatever the status, a control still `resetting` (a Reset the server has
 * not finished, whose status reads `ready`) offers Retry reset first.
 *
 * The message box follows the control state the way the server's
 * `send_chat_message` does (its `delivery`): a message goes now while the
 * employee runs, starts or resumes, waits while it is paused or pausing,
 * and cannot be sent otherwise.
 */

import type { EmployeeSummary } from './schemas';
import type {
  WorkflowControlPendingMutation,
  WorkflowControlState,
  WorkflowControlStatus,
} from '@/contexts/WebSocketContext';

/** `live` is the Workspace's "watching now" status (workspaceStatus), not an employee state. */
export type StatusTone = 'working' | 'ready' | 'paused' | 'attention' | 'waiting' | 'live';

export type PrimaryAction =
  | { kind: 'pause' }
  | { kind: 'resume' }
  /** `again`: the last run failed; `start_employee` resets it first. */
  | { kind: 'start'; again?: boolean }
  /** Retry reset: send a Reset the server has not finished again. */
  | { kind: 'reset' }
  | { kind: 'connect_ai' }
  | { kind: 'open_workflow' };

export interface EmployeePresentation {
  pill: { label: string; tone: StatusTone };
  /** The working pip pulses; nothing else does. */
  pulse: boolean;
  primary: PrimaryAction;
  /** Label for the primary button while a lifecycle change is in flight. */
  busyLabel: string | null;
}

const BUSY: Record<WorkflowControlPendingMutation['action'], string> = {
  start: 'Starting…',
  pause: 'Stopping…',
  resume: 'Resuming…',
  reset: 'Resetting…',
};

/** What waits for the owner in the chat: drafts to check, and connections
 *  their work needs. */
export function waitingForOwner(employee: EmployeeSummary): number {
  return employee.pending_approvals + employee.needed_connections;
}

/** The pill: the first row of the table above that matches. */
function pillOf(
  employee: EmployeeSummary,
  pending: WorkflowControlPendingMutation | undefined,
  answering: boolean,
): { label: string; tone: StatusTone } {
  if (waitingForOwner(employee) > 0 || employee.browser_request !== null) return { label: 'Needs you', tone: 'waiting' };
  const { state } = employee.control;
  if (pending?.action === 'start' || state === 'starting') return { label: BUSY.start, tone: 'ready' };
  if (state === 'resuming') return { label: BUSY.resume, tone: 'ready' };
  switch (employee.status) {
    case 'working':
      return answering ? { label: 'Working', tone: 'working' } : { label: 'Ready', tone: 'ready' };
    case 'paused':
      return { label: 'Stopped', tone: 'paused' };
    case 'attention':
      return { label: 'Needs attention', tone: 'attention' };
    case 'ready':
    default:
      return { label: 'Not started', tone: 'paused' };
  }
}

/** What starting needs first: an AI model, since nothing can answer without one. */
function startBlocker(employee: EmployeeSummary): PrimaryAction | null {
  return employee.needs_ai ? { kind: 'connect_ai' } : null;
}

function primaryAction(employee: EmployeeSummary): PrimaryAction {
  const { control } = employee;
  // A Reset the server has not finished stays resetting until it finishes
  // or is sent again; nothing can start them meanwhile.
  if (control.state === 'resetting' && control.can_reset) return { kind: 'reset' };
  switch (employee.status) {
    case 'working':
      return control.can_pause ? { kind: 'pause' } : { kind: 'open_workflow' };
    case 'paused':
      return control.can_resume ? { kind: 'resume' } : { kind: 'open_workflow' };
    case 'attention':
      if (control.can_resume) return { kind: 'resume' };
      // A failed run has neither can_start nor can_resume, but
      // start_employee resets a failed employee and starts it again.
      if (control.state === 'failed') return startBlocker(employee) ?? { kind: 'start', again: true };
      return { kind: 'open_workflow' };
    case 'ready':
    default:
      return startBlocker(employee) ?? (control.can_start ? { kind: 'start' } : { kind: 'open_workflow' });
  }
}

export function presentEmployee(
  employee: EmployeeSummary,
  pending?: WorkflowControlPendingMutation,
  answering = false,
): EmployeePresentation {
  const pill = pillOf(employee, pending, answering);
  return {
    pill,
    // Only a green working dot pulses (its ring is green), so only while answering.
    pulse: pill.tone === 'working',
    primary: primaryAction(employee),
    busyLabel: pending ? BUSY[pending.action]
      : employee.control.state === 'pausing' ? 'Stopping…'
      : employee.control.state === 'resuming' ? 'Resuming…' : null,
  };
}

/** The button label while a lifecycle change is on its way. */
export function busyLabelFor(action: WorkflowControlPendingMutation['action']): string {
  return BUSY[action];
}

/** Opening the employee's workflow in the editor. */
export const OPEN_IN_DEV_LABEL = 'Open in Dev mode';

export function primaryActionLabel(action: PrimaryAction): string {
  switch (action.kind) {
    case 'pause':
      return 'Stop';
    case 'resume':
      return 'Resume';
    case 'start':
      return action.again ? 'Start again' : 'Start';
    case 'reset':
      return 'Retry reset';
    case 'connect_ai':
      return 'Connect an AI model';
    case 'open_workflow':
      return OPEN_IN_DEV_LABEL;
  }
}

// ----- the Workspace -----

/**
 * The Workspace's status (the dock's dot and floating pill, the header
 * button's dot): the pill above, except Live while they work and Waiting
 * while the owner has their screen. First match wins:
 *
 * | When                     | Status (status tone)       |
 * |--------------------------|----------------------------|
 * | the owner has the screen | Waiting (waiting)          |
 * | the pill says Needs you  | Needs you (waiting)        |
 * | working                  | Live (live, blinks red)    |
 * | otherwise                | the pill's label and tone  |
 */
export function workspaceStatus(employee: EmployeeSummary, takenOver: boolean): { label: string; tone: StatusTone } {
  if (takenOver) return { label: 'Waiting', tone: 'waiting' };
  const pill = pillOf(employee, undefined, false);
  if (pill.tone === 'waiting') return pill;
  if (employee.status === 'working') return { label: 'Live', tone: 'live' };
  return pill;
}

// ----- the message box -----

/** `send`: delivered now. `queue`: waits for Resume. `start`: nothing to send to yet. */
export type TalkMode = 'send' | 'queue' | 'start';

const TALK_MODE: Record<WorkflowControlState, TalkMode> = {
  running: 'send',
  starting: 'send',
  resuming: 'send',
  paused: 'queue',
  pausing: 'queue',
  never_started: 'start',
  ready: 'start',
  resetting: 'start',
  failed: 'start',
};

export function talkMode(control: WorkflowControlStatus): TalkMode {
  return TALK_MODE[control.state] ?? 'start';
}

/** The line above the message box, or null while messages go straight through.
 *  `queued`: a message sent while paused is waiting. */
export function talkNoticeText(mode: TalkMode, name: string, queued = false): string | null {
  switch (mode) {
    case 'send':
      return null;
    case 'queue':
      return queued
        ? `Your message is waiting. ${name} will read it when you resume them.`
        : `${name} is paused. They’ll read your message when you resume them.`;
    case 'start':
      return `${name} isn’t running, so they can’t read messages right now.`;
  }
}

/** The line beside their main action for an employee who cannot take
 *  messages here at all (Talk off or unsupported): only their state. */
export function stateNoticeText(mode: TalkMode, name: string): string | null {
  switch (mode) {
    case 'send':
      return null;
    case 'queue':
      return `${name} is paused.`;
    case 'start':
      return `${name} isn’t running.`;
  }
}

// ----- a new hire's first day -----

/** Where a new hire's start is (employee/FirstDay): `ready` once they run,
 *  `starting` while the start is under way (the hire started them, and
 *  their activation has not settled: held for an AI model, failed, or
 *  gone through), `stopped` when it did not go ahead. */
export type FirstDayPhase = 'starting' | 'ready' | 'stopped';

export function firstDayPhase(employee: EmployeeSummary, started: boolean): FirstDayPhase {
  const { state } = employee.control;
  if (state === 'running') return 'ready';
  if (state === 'starting' || state === 'resuming') return 'starting';
  // Gone through: a later Reset left them ready, with nothing under way.
  const activation = employee.activation_state;
  const settled = activation === 'blocked' || activation === 'failed' || activation === 'running';
  return started && !settled && (state === 'never_started' || state === 'ready') ? 'starting' : 'stopped';
}

/** Why a new hire is not running, beside their main action. */
export function firstDayNote(employee: EmployeeSummary): string | null {
  if (employee.needs_ai) return 'Connect an AI model first.';
  // Only the hire's own start: one that failed after they ran gets the usual line.
  if (employee.activation_state === 'failed' || (employee.control.state === 'failed' && employee.activation_state !== 'running')) {
    return `${employee.name} couldn’t start.`;
  }
  return stateNoticeText(talkMode(employee.control), employee.name);
}

/** The one line under a new hire's name on their first-day strip
 *  (employee/FirstDay): their start under way, how it went, or why it did
 *  not go ahead (firstDayNote). */
export function firstDayLine(employee: EmployeeSummary, phase: FirstDayPhase, nodeCount: number | null): string {
  const { name } = employee;
  if (phase === 'starting') return `Starting ${name}…`;
  if (phase === 'stopped') return firstDayNote(employee) ?? '';
  const ready = employee.talk.state === 'on' ? 'Ready to talk' : `${name} is running`;
  return nodeCount === null ? ready : `${ready} · ${nodeCount} blocks`;
}

/** Said before anything that restarts an employee (Turn on Talk, Apply): a
 *  restart cancels the drafts waiting for the owner. */
export function restartDraftsWarning(name: string, drafts: number): string {
  const them = drafts === 1 ? 'it' : 'them';
  return `${name} has ${drafts} ${drafts === 1 ? 'draft' : 'drafts'} waiting for you. Restarting throws ${them} away, so check ${them} first.`;
}

// ----- token classes (Tailwind scans these literals) -----

/** Status pill: tinted fill and border, readable ink. */
export const STATUS_PILL_CLASS: Record<StatusTone, string> = {
  working: 'bg-status-working-fill border-status-working-border text-status-working-ink',
  ready: 'bg-status-ready-fill border-status-ready-border text-status-ready-ink',
  paused: 'bg-status-paused-fill border-status-paused-border text-status-paused-ink',
  attention: 'bg-status-attention-fill border-status-attention-border text-status-attention-ink',
  waiting: 'bg-status-waiting-fill border-status-waiting-border text-status-waiting-ink',
  // Live is red: the danger tokens.
  live: 'bg-danger-soft border-danger-border text-destructive',
};

/** Status dot (the sidebar pip, the pill's dot, the Workspace's dot). */
export const STATUS_DOT_CLASS: Record<StatusTone, string> = {
  working: 'bg-status-working-dot',
  ready: 'bg-status-ready-dot',
  paused: 'bg-status-paused-dot',
  attention: 'bg-status-attention-dot',
  waiting: 'bg-status-waiting-dot',
  // Red, and blinks rather than rings (design handoff "Live");
  // animations.css stops it under reduced motion.
  live: 'bg-destructive opencompany-pip-pulse',
};

export { AVATAR_CLASS, initialOf } from '@/components/catalog/presentation';
