/** Shared by the employee's work pill (EmployeeWork) and the team's task
 *  board (TeamTasks). */

/** What a step's state or outcome says, in neutral words. */
export const STEP_LABELS: Record<string, string> = {
  queued: 'Queued', waiting: 'Waiting', running: 'In progress', reviewing: 'Checking the result',
  done: 'Finished', failed: 'Needs attention', cancelled: 'Stopped', stopping: 'Stopping',
  reviewed_blocker: 'Blocked at review', parent_closed: 'Closed with parent task',
  auto_accepted: 'Accepted automatically',
};

/** Refresh is a neutral outline: colour marks a state or a role, not a refresh. */
export const REFRESH_BUTTON = 'border-border-default text-fg-default';
