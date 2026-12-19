/**
 * Sign in with Google, the desktop app's sign-in, inside the gate's
 * ConnectScreen where LoginPage sits for an install with a login of its
 * own. The app never talks to Google: the button asks the server for an
 * address on opencompany.sh and opens it in the browser, the person signs
 * in there, and the server receives the answer (docs-internal/account_link.md).
 *
 * Everything shown comes from the server's `account` answer:
 *
 * | `attempt`   | Shows                                                     |
 * |-------------|-----------------------------------------------------------|
 * | none        | the button (and why, when the account signed this copy out) |
 * | `waiting`   | "Finish signing in in your browser", the link again, Cancel |
 * | `cancelled` | that it was cancelled in the browser, and the button      |
 * | `expired`   | that it ran out of time, and the button                   |
 * | `failed`    | what the server said, and the button                      |
 *
 * While it waits, the screen asks the server every ACCOUNT_SIGN_IN.POLL_MS;
 * a sign-in this window began that the server no longer knows (it was
 * restarted) reads as expired. Once signed in, the card gives way to
 * SignedIn, as after a password sign-in.
 */

import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowRight, CircleAlert, ExternalLink } from 'lucide-react';

import { Alert, AlertDescription } from '@/components/ui/alert';
import { Button } from '@/components/ui/button';
import { RingSpinner } from '@/components/ui/ring-spinner';
import { useAuth } from '@/contexts/AuthContext';
import { ENERGY, setEnergyTarget } from '@/features/home/orb/orb';
import { OrbSlot } from '@/features/home/orb/OrbSlot';
import { ACCOUNT_SIGN_IN } from '@/lib/connectionConfig';
import { rise, shake } from '@/lib/motion';
import { SignedIn } from './SignedIn';

const SIGNED_OUT_ELSEWHERE = 'This computer was signed out of your OpenCompany account. Sign in again to keep working.';
const CANCELLED = 'Sign-in was cancelled in the browser.';
const EXPIRED = 'That sign-in ran out of time. Start it again.';
const FAILED = 'The sign-in did not complete. Start it again.';

/** The site the browser was sent to, for the waiting line. */
function siteOf(url: string | null): string | null {
  if (!url) return null;
  try {
    return new URL(url).host;
  } catch {
    return null;
  }
}

export function AccountSignIn() {
  const {
    account,
    isAuthenticated,
    user,
    accountStarting,
    accountSignInStarted,
    accountError,
    startAccountSignIn,
    cancelAccountSignIn,
    checkAuth,
  } = useAuth();
  const [url, setUrl] = useState<string | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);

  const attempt = account?.attempt ?? null;
  const waiting = attempt === 'waiting';
  const busy = waiting || accountStarting;

  useLayoutEffect(() => {
    rise(cardRef.current);
  }, []);

  useEffect(() => {
    if (!waiting) return undefined;
    const timer = window.setInterval(() => void checkAuth(), ACCOUNT_SIGN_IN.POLL_MS);
    return () => window.clearInterval(timer);
  }, [waiting, checkAuth]);

  useEffect(() => {
    setEnergyTarget(busy ? ENERGY.generating : ENERGY.idle);
  }, [busy]);
  useEffect(() => () => setEnergyTarget(ENERGY.idle), []);

  const start = async () => {
    const next = await startAccountSignIn();
    if (!next) {
      shake(cardRef.current);
      return;
    }
    setUrl(next);
    // The desktop shell hands an address outside the app to the system browser.
    window.open(next, '_blank', 'noopener,noreferrer');
  };

  const cancel = () => {
    setUrl(null);
    void cancelAccountSignIn();
  };

  if (isAuthenticated) {
    return (
      <div className="flex w-full max-w-100 flex-col items-center gap-4.5">
        <OrbSlot size="login" />
        <SignedIn created={false} name={user?.display_name ?? ''} />
      </div>
    );
  }

  // What went wrong last time, or why this copy has to sign in again.
  const problem =
    accountError ??
    (attempt === 'cancelled'
      ? CANCELLED
      : attempt === 'expired' || (attempt === null && accountSignInStarted)
        ? EXPIRED
        : attempt === 'failed'
          ? (account?.message ?? FAILED)
          : null);
  const notice = !problem && account?.notice === 'signed_out_elsewhere' ? SIGNED_OUT_ELSEWHERE : null;
  const site = siteOf(url);

  return (
    <div className="flex w-full max-w-100 flex-col items-center gap-4.5">
      <OrbSlot size="login" />
      <div
        ref={cardRef}
        className="flex w-full flex-col gap-5 rounded-draft border border-border-default bg-bg-panel p-7 text-center shadow-float"
      >
        {waiting ? (
          <>
            <div className="flex flex-col gap-2">
              <h1 className="m-0 text-xl leading-tight font-semibold tracking-hero text-fg-default">
                Finish signing in in your browser
              </h1>
              <p className="m-0 text-sm text-fg-muted">
                {site ? `A page opened at ${site}.` : 'A sign-in page is open in your browser.'} Sign in with Google there
                and press Continue. Your team opens here when it is done.
              </p>
            </div>
            <p role="status" className="m-0 flex items-center justify-center gap-2 text-sm text-fg-muted">
              <RingSpinner className="size-3 border-border-default border-t-fg-default" />
              Waiting for your browser…
            </p>
            <div className="flex flex-col gap-2">
              {url ? (
                <Button
                  asChild
                  variant="quiet"
                  className="h-10 w-full gap-2 rounded-row border-border-default text-base font-semibold text-fg-default"
                >
                  <a href={url} target="_blank" rel="noopener noreferrer">
                    Open the page again
                    <ExternalLink aria-hidden className="size-3.75" />
                  </a>
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="quiet"
                  onClick={start}
                  disabled={accountStarting}
                  className="h-10 w-full gap-2 rounded-row border-border-default text-base font-semibold text-fg-default"
                >
                  Open the page again
                  <ExternalLink aria-hidden className="size-3.75" />
                </Button>
              )}
              <Button type="button" variant="link" onClick={cancel} className="h-auto p-0 text-row font-semibold text-fg-muted">
                Cancel
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className="flex flex-col gap-2">
              <h1 className="m-0 text-xl leading-tight font-semibold tracking-hero text-fg-default">Sign in to OpenCompany</h1>
              <p className="m-0 text-sm text-fg-muted">
                Use your Google account. Your browser opens to sign you in, then brings you back here.
              </p>
            </div>

            {problem && (
              <Alert
                variant="destructive"
                aria-live="assertive"
                className="rounded-row border-danger-border bg-danger-soft px-3 py-2.5 text-left text-sm"
              >
                <CircleAlert aria-hidden className="size-3.75" />
                <AlertDescription>{problem}</AlertDescription>
              </Alert>
            )}
            {notice && (
              <p role="status" className="m-0 rounded-row border border-border-default bg-bg-app px-3 py-2.5 text-left text-sm text-fg-default">
                {notice}
              </p>
            )}

            <Button
              type="button"
              variant="invert"
              onClick={start}
              disabled={accountStarting}
              className="h-10.5 w-full gap-2 rounded-row text-base font-semibold disabled:bg-fg-default disabled:text-bg-app disabled:opacity-70"
            >
              {accountStarting ? (
                <>
                  <RingSpinner className="size-3.5 border-fg-faint border-t-bg-app" />
                  Opening your browser…
                </>
              ) : (
                <>
                  Sign in with Google
                  <ArrowRight aria-hidden strokeWidth={2.25} />
                </>
              )}
            </Button>
          </>
        )}
      </div>
    </div>
  );
}

export default AccountSignIn;
