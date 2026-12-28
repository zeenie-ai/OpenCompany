/**
 * Normal mode's sidebar (design handoff "Sidebar"): the logo, "New
 * employee", the team, and the owner's profile. Collapses to nothing
 * (width + opacity); the header then shows the logo and an open button.
 * Each employee's row shows their role and what they cost this month, or
 * since their last Reset this month (`get_workflow_costs`, the figure their
 * Usage shows), left out while it can't be read.
 */

import { useLayoutEffect, useRef, useState } from 'react';
import { PanelLeft, Plus, Settings, X } from 'lucide-react';
import { OcLogo } from '@/components/brand/Logo';
import { Button } from '@/components/ui/button';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Skeleton } from '@/components/ui/skeleton';
import { useAuth } from '@/contexts/AuthContext';
import { useWorkflowCostsQuery } from '@/hooks/useUsageQueries';
import { monthDay, usd } from '@/lib/format';
import { animate, finished } from '@/lib/motion';
import { cn } from '@/lib/utils';
import { getDefaultEmployeeAvatar } from '../data/avatars';
import { useEmployeesQuery } from '../data/employees';
import { useAnswering } from '../data/liveTask';
import { presentEmployee, waitingForOwner } from '../data/presentation';
import { useOwnerSettings } from '../data/profile';
import type { EmployeeSummary } from '../data/schemas';
import { useHomeStore } from '../state/homeStore';
import { Avatar, MicroLabel } from '../ui/primitives';
import { useWorkflowControlPending } from '@/stores/workflowControlStore';
import { useAppStore } from '@/store/useAppStore';
import { pillToast } from '../ui/pillToast';

/** `cost` is this month's USD, counted from `resetOn` when the employee was
 *  Reset this month, or undefined while it can't be read. */
function EmployeeRow({
  employee,
  selected,
  cost,
  resetOn = null,
}: {
  employee: EmployeeSummary;
  selected: boolean;
  cost: number | undefined;
  resetOn?: string | null;
}) {
  const showEmployee = useHomeStore((s) => s.showEmployee);
  const glow = useHomeStore((s) => (s.glow?.workflowId === employee.workflow_id ? s.glow.nonce : 0));
  const pending = useWorkflowControlPending(employee.workflow_id);
  const answering = useAnswering(employee);
  const ref = useRef<HTMLButtonElement>(null);
  const rowRef = useRef<HTMLDivElement>(null);
  const view = presentEmployee(employee, pending, answering);
  const deleteWorkflow = useAppStore((s) => s.deleteWorkflow);
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const deletingRef = useRef(false);

  // Confirming closes the dialog and folds the row away (design handoff
  // "Delete"), then deletes. On success the row leaves with the employee;
  // on failure the fold is cancelled, so the row is back as it was.
  const remove = async () => {
    if (deletingRef.current) return;
    deletingRef.current = true;
    setDeleting(true);
    setConfirming(false);
    const row = rowRef.current;
    const collapse = row
      ? animate(
          row,
          [
            { opacity: 1, height: `${row.offsetHeight}px`, overflow: 'hidden' },
            { opacity: 0, height: '0px', transform: 'translateX(-12px)', overflow: 'hidden' },
          ],
          { duration: 'slow', fill: 'forwards' },
        )
      : null;
    try {
      await finished(collapse);
      if (!(await deleteWorkflow(employee.workflow_id))) throw new Error('Delete failed');
      pillToast(`${employee.name} was deleted`);
    } catch {
      collapse?.cancel();
      pillToast(`Couldn’t delete ${employee.name}. Try again.`, { tone: 'error' });
    } finally {
      deletingRef.current = false;
      setDeleting(false);
    }
  };

  // A new hire drops into the list with a green glow (design handoff "Hire").
  useLayoutEffect(() => {
    if (!glow) return;
    animate(
      ref.current,
      [
        {
          opacity: 0,
          transform: 'translateY(-24px) scale(.9)',
          boxShadow: 'var(--glow-hire)',
        },
        {
          opacity: 1,
          transform: 'none',
          boxShadow: 'var(--glow-hire-settle)',
          offset: 0.6,
        },
        { opacity: 1, transform: 'none', boxShadow: '0 0 0 0 transparent' },
      ],
      { duration: 'glow', easing: 'spring', fill: 'backwards' },
    );
  }, [glow]);

  return (
    <div
      ref={rowRef}
      className={cn(
        'group flex w-full items-center rounded-row text-fg-default transition-colors hover:bg-bg-hover',
        selected && 'bg-bg-hover',
      )}
    >
      <button
        ref={ref}
        type="button"
        data-employee-row={employee.workflow_id}
        aria-current={selected ? 'page' : undefined}
        onClick={() => showEmployee(employee.workflow_id)}
        className="flex min-h-12.5 min-w-0 flex-1 items-center gap-2.5 rounded-row px-2.5 py-1.5 text-left"
      >
        <Avatar name={employee.name} colorRole={employee.color_role} photo={employee.photo_url} fallbackPhoto={getDefaultEmployeeAvatar(employee.workflow_id)} status={view.pill.tone} pulse={view.pulse} />
        <span className="flex min-w-0 flex-1 flex-col gap-px">
          <span className="truncate text-row font-medium">{employee.name}</span>
          <span className="truncate text-xs text-fg-muted">
            {employee.role}
            {cost !== undefined && (
              <>
                {employee.role && ' · '}
                <span
                  title={resetOn ? `Cost since the reset on ${monthDay(resetOn)}, an estimate` : 'This month’s cost, an estimate'}
                  className="tabular-nums"
                >
                  <span className="sr-only">{resetOn ? `Since the reset on ${monthDay(resetOn)}: ` : 'This month: '}</span>
                  {usd(cost)}
                </span>
              </>
            )}
          </span>
        </span>
        {waitingForOwner(employee) > 0 && (
          <span
            className="grid h-5 min-w-5 shrink-0 place-items-center rounded-pill border border-status-waiting-border bg-status-waiting-fill px-1.5 font-mono text-2xs font-semibold text-status-waiting-ink"
            aria-label={`${waitingForOwner(employee)} waiting for you`}
          >
            {waitingForOwner(employee)}
          </span>
        )}
      </button>
      {/* Neutral, not the stop tint: the dialog's Delete is the
          destructive step. */}
      <Button
        variant="quiet"
        size="icon-sm"
        aria-label={`Delete ${employee.name}`}
        title={`Delete ${employee.name}`}
        disabled={deleting}
        onClick={() => setConfirming(true)}
        className="mr-1 size-7.5 shrink-0 opacity-100 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 [@media(hover:hover)]:opacity-0"
      >
        <X aria-hidden className="size-3.75" />
      </Button>
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete {employee.name}?</AlertDialogTitle>
            <AlertDialogDescription>This removes the employee and their workflow. This cannot be undone.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              onClick={(event) => { event.preventDefault(); void remove(); }}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

function TeamList() {
  const { data: employees, isLoading, isError, refetch } = useEmployeesQuery();
  const { data: costs } = useWorkflowCostsQuery();
  const view = useHomeStore((s) => s.view);
  const selectedId = view.kind === 'employee' ? view.workflowId : null;
  // An employee with no row had nothing booked this month. The figure counts
  // from the employee's last Reset, as their Usage does.
  const costRow = (workflowId: string) => costs?.workflows.find((workflow) => workflow.workflowId === workflowId);
  const costOf = (workflowId: string) => (costs ? (costRow(workflowId)?.costSinceReset ?? 0) : undefined);

  return (
    <>
      <div className="flex items-center px-2.5 pt-4.5 pb-1.5">
        <MicroLabel>AI employees</MicroLabel>
        <span className="ml-auto font-mono text-2xs font-medium tracking-label text-fg-faint">{employees?.length ?? ''}</span>
      </div>
      <nav aria-label="AI employees" className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-x-hidden overflow-y-auto">
        {isLoading &&
          [0, 1, 2].map((i) => (
            <div key={i} className="flex min-h-12.5 items-center gap-2.5 px-2.5">
              <Skeleton className="size-8 rounded-full" />
              <div className="flex flex-1 flex-col gap-1.5">
                <Skeleton className="h-3 w-24" />
                <Skeleton className="h-2.5 w-32" />
              </div>
            </div>
          ))}
        {isError && (
          <button type="button" onClick={() => void refetch()} className="px-2.5 py-2 text-left text-xs text-fg-muted hover:text-fg-default">
            Couldn’t load your team. Try again
          </button>
        )}
        {employees?.length === 0 && (
          <p className="px-2.5 py-2 text-xs text-fg-faint">Nobody on the team yet. Describe a job to hire your first employee.</p>
        )}
        {employees?.map((employee) => (
          <EmployeeRow
            key={employee.workflow_id}
            employee={employee}
            selected={employee.workflow_id === selectedId}
            cost={costOf(employee.workflow_id)}
            resetOn={costRow(employee.workflow_id)?.resetOn ?? null}
          />
        ))}
      </nav>
    </>
  );
}

function ProfileRow() {
  const openSettings = useHomeStore((s) => s.openSettings);
  const { data: settings } = useOwnerSettings();
  // The name the owner gave here, else the one on the account this copy of
  // the app is signed in to (the desktop app), whose picture shows too.
  const { account } = useAuth();
  const name = String(settings?.profile_full_name ?? '').trim() || (account?.user?.name ?? '').trim();
  return (
    <div className="border-t border-border-default pt-2">
      <button
        type="button"
        onClick={() => openSettings('profile')}
        className="flex w-full items-center gap-2.5 rounded-row p-2 text-left text-fg-default transition-colors hover:bg-bg-hover"
      >
        <Avatar name={name || 'You'} photo={account?.user?.picture || null} colorRole="agent" size="sm" plain />
        <span className="truncate text-sm font-medium">{name || 'Your profile'}</span>
        <Settings aria-hidden className="ml-auto size-3.75 shrink-0 text-fg-faint" />
        <span className="sr-only">Settings</span>
      </button>
    </div>
  );
}

export function HomeSidebar() {
  const open = useHomeStore((s) => s.sidebarOpen);
  const toggleSidebar = useHomeStore((s) => s.toggleSidebar);
  const showHire = useHomeStore((s) => s.showHire);
  const logoPulse = useHomeStore((s) => s.logoPulse);

  return (
    <aside
      aria-label="Your team"
      aria-hidden={!open}
      inert={!open}
      className={cn(
        'flex shrink-0 flex-col gap-1 overflow-hidden border-border-default bg-bg-panel whitespace-nowrap transition-[width,opacity,padding] motion-reduce:transition-none',
        open
          ? 'w-(--w-home-sidebar) border-r p-3 opacity-100 duration-(--dur-sidebar-in) ease-spring'
          : 'w-0 border-r-0 p-0 opacity-0 duration-(--dur-sidebar-out) ease-(--ease-default)',
      )}
    >
      <div className="flex items-center px-1 pt-1 pb-3.5">
        <OcLogo size="sidebar" intro pulseNonce={logoPulse} />
        <Button
          variant="quiet"
          size="icon-sm"
          onClick={toggleSidebar}
          aria-label="Close sidebar"
          title="Close sidebar"
          className="ml-auto size-7.5 rounded-lg"
        >
          <PanelLeft className="size-4.25" strokeWidth={1.75} />
        </Button>
      </div>
      {/* Neutral, not an action intent: Home colours only state (status
          dots) and role (avatars), and `run` means Start. */}
      <Button
        variant="quiet"
        onClick={() => showHire({ focus: true })}
        className="h-9.5 w-full justify-start gap-2.5 rounded-row border-border-default px-3 font-semibold text-fg-default"
      >
        <Plus aria-hidden className="size-4" />
        New employee
      </Button>
      <TeamList />
      <ProfileRow />
    </aside>
  );
}

export default HomeSidebar;
