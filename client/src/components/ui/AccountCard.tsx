/**
 * Whose opencompany.sh account this copy of the app is signed in to, with
 * Sign out. One component for both modes: Home's Settings > Profile and
 * Dev's Settings panel mount it. It shows nothing in an install that does
 * not ask for the account sign-in (docs-internal/account_link.md).
 *
 * Sign out asks first: it ends the sign-in at opencompany.sh and puts the
 * app back on its sign-in screen. What the app holds on this computer
 * stays.
 */

import { useState } from 'react';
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
import { Button } from '@/components/ui/button';
import { AvatarFace } from '@/components/catalog/primitives';
import { useAuth } from '@/contexts/AuthContext';
import { cn } from '@/lib/utils';

export function AccountCard({ className }: { className?: string }) {
  const { account, logout, logoutError } = useAuth();
  const [confirming, setConfirming] = useState(false);
  if (!account?.signed_in) return null;

  const name = account.user?.name ?? '';
  const email = account.user?.email ?? '';
  const title = name || email || 'Your account';

  return (
    <div className={cn('flex flex-col gap-2', className)}>
      <div className="flex items-center gap-4 rounded-card border border-border-default bg-bg-elevated p-4">
        <span
          aria-hidden
          className="grid size-12 shrink-0 place-items-center rounded-full border border-border-default bg-bg-hover text-lg font-semibold text-fg-default"
        >
          <AvatarFace name={title} photo={account.user?.picture || null} />
        </span>
        <div className="flex min-w-0 flex-1 flex-col gap-0.75">
          <span className="truncate text-base font-semibold text-fg-default">{title}</span>
          <span className="truncate font-mono text-xs text-fg-faint">
            {name && email ? `${email} · signed in with Google` : 'Signed in with Google'}
          </span>
        </div>
        <Button
          type="button"
          variant="quiet"
          onClick={() => setConfirming(true)}
          className="h-8.5 shrink-0 border-border-default px-3.5 font-semibold text-fg-default"
        >
          Sign out
        </Button>
      </div>
      {logoutError && (
        <p role="alert" className="m-0 text-sm text-destructive">
          {logoutError}
        </p>
      )}
      <AlertDialog open={confirming} onOpenChange={setConfirming}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Sign out of OpenCompany on this computer?</AlertDialogTitle>
            <AlertDialogDescription>
              The app goes back to its sign-in screen until you sign in again. Your employees and everything they hold on
              this computer stay.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Not now</AlertDialogCancel>
            <AlertDialogAction onClick={() => void logout()}>Sign out</AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

export default AccountCard;
