/**
 * Sign in with Google, the desktop app's sign-in screen (AccountSignIn):
 * the button opens the address the server gives in the browser; while the
 * browser has it the screen says so, offers the page again and Cancel, and
 * asks the server whether it is done; each way it can end says what
 * happened beside the button; a copy the account signed out says why; and
 * once signed in the welcome takes the card's place.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, fireEvent, render, screen } from '@testing-library/react';
import type { AccountStatus } from '@/contexts/AuthContext';
import { ACCOUNT_SIGN_IN } from '@/lib/connectionConfig';
import { installWaapiStub } from '@/test/waapi';

const SIGNED_OUT: AccountStatus = { required: true, signed_in: false, user: null, notice: null, attempt: null, message: null };
const START = 'https://site.example/auth/app/start?state=abc';

let auth: {
  account: AccountStatus;
  isAuthenticated: boolean;
  user: { display_name: string } | null;
  accountStarting: boolean;
  accountSignInStarted: boolean;
  accountError: string | null;
  startAccountSignIn: ReturnType<typeof vi.fn>;
  cancelAccountSignIn: ReturnType<typeof vi.fn>;
  checkAuth: ReturnType<typeof vi.fn>;
};

vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => auth }));
vi.mock('../SignedIn', () => ({ SignedIn: ({ name }: { name: string }) => <p>Welcome back, {name}</p> }));

import { AccountSignIn } from '../AccountSignIn';

let getContext: ReturnType<typeof vi.spyOn>;
let open: ReturnType<typeof vi.spyOn>;

beforeEach(() => {
  installWaapiStub();
  // No WebGL in jsdom: the orb's slot shows the mark.
  getContext = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null);
  open = vi.spyOn(window, 'open').mockReturnValue(null);
  auth = {
    account: SIGNED_OUT,
    isAuthenticated: false,
    user: null,
    accountStarting: false,
    accountSignInStarted: false,
    accountError: null,
    startAccountSignIn: vi.fn(async () => START),
    cancelAccountSignIn: vi.fn(async () => {}),
    checkAuth: vi.fn(async () => true),
  };
});

afterEach(() => {
  getContext.mockRestore();
  open.mockRestore();
  vi.useRealTimers();
});

describe('Sign in with Google', () => {
  it('opens the address the server gives in the browser', async () => {
    render(<AccountSignIn />);
    expect(screen.getByRole('heading', { name: 'Sign in to OpenCompany' })).toBeInTheDocument();

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Sign in with Google' }));
    });

    expect(auth.startAccountSignIn).toHaveBeenCalledTimes(1);
    expect(open).toHaveBeenCalledWith(START, '_blank', 'noopener,noreferrer');
  });

  it('opens nothing when the sign-in could not be begun, and says why', async () => {
    auth.startAccountSignIn = vi.fn(async () => null);
    const { rerender } = render(<AccountSignIn />);

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Sign in with Google' }));
    });
    expect(open).not.toHaveBeenCalled();

    auth = { ...auth, accountError: 'Can’t reach OpenCompany. Make sure it’s running, then try again.' };
    rerender(<AccountSignIn />);
    expect(screen.getByRole('alert')).toHaveTextContent('Can’t reach OpenCompany');
  });

  it('says the browser has it, offers the page again and asks the server whether it is done', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const { rerender } = render(<AccountSignIn />);
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Sign in with Google' }));
    });
    auth = { ...auth, account: { ...SIGNED_OUT, attempt: 'waiting' }, accountSignInStarted: true };
    rerender(<AccountSignIn />);

    expect(screen.getByRole('heading', { name: 'Finish signing in in your browser' })).toBeInTheDocument();
    expect(screen.getByText(/A page opened at site\.example\./)).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Waiting for your browser');
    const again = screen.getByRole('link', { name: 'Open the page again' });
    expect(again).toHaveAttribute('href', START);
    expect(again).toHaveAttribute('target', '_blank');
    expect(again).toHaveAttribute('rel', 'noopener noreferrer');

    expect(auth.checkAuth).not.toHaveBeenCalled();
    await act(async () => {
      vi.advanceTimersByTime(ACCOUNT_SIGN_IN.POLL_MS * 2);
    });
    expect(auth.checkAuth).toHaveBeenCalledTimes(2);
  });

  it('resumes a waiting sign-in after a reload, where the address is no longer known', async () => {
    auth.account = { ...SIGNED_OUT, attempt: 'waiting' };
    render(<AccountSignIn />);

    expect(screen.getByText(/A sign-in page is open in your browser\./)).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Open the page again' }));
    });
    // A new sign-in: the server keeps one at a time.
    expect(auth.startAccountSignIn).toHaveBeenCalledTimes(1);
    expect(open).toHaveBeenCalledWith(START, '_blank', 'noopener,noreferrer');
  });

  it('stops asking once it no longer waits, and Cancel gives the sign-in up', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    auth.account = { ...SIGNED_OUT, attempt: 'waiting' };
    const { rerender } = render(<AccountSignIn />);

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(auth.cancelAccountSignIn).toHaveBeenCalledTimes(1);

    auth = { ...auth, account: SIGNED_OUT };
    rerender(<AccountSignIn />);
    await act(async () => {
      vi.advanceTimersByTime(ACCOUNT_SIGN_IN.POLL_MS * 3);
    });
    expect(auth.checkAuth).not.toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'Sign in with Google' })).toBeInTheDocument();
  });

  it.each([
    ['cancelled', null, 'Sign-in was cancelled in the browser.'],
    ['expired', null, 'That sign-in ran out of time. Start it again.'],
    ['failed', 'Couldn’t reach site.example. Check the connection and try again.', 'Couldn’t reach site.example.'],
    ['failed', null, 'The sign-in did not complete. Start it again.'],
  ] as const)('says what happened when the sign-in ends %s, beside the button', (attempt, message, shown) => {
    auth.account = { ...SIGNED_OUT, attempt, message };
    render(<AccountSignIn />);

    expect(screen.getByRole('alert')).toHaveTextContent(shown);
    expect(screen.getByRole('button', { name: 'Sign in with Google' })).toBeEnabled();
  });

  it('reads a sign-in the server no longer knows as run out', () => {
    // The server was restarted while the browser had the sign-in.
    auth.accountSignInStarted = true;
    render(<AccountSignIn />);

    expect(screen.getByRole('alert')).toHaveTextContent('That sign-in ran out of time.');
  });

  it('says why a copy the account signed out has to sign in again', () => {
    auth.account = { ...SIGNED_OUT, notice: 'signed_out_elsewhere' };
    render(<AccountSignIn />);

    expect(screen.getByRole('status')).toHaveTextContent('This computer was signed out of your OpenCompany account.');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('gives way to the welcome once signed in', () => {
    auth = { ...auth, isAuthenticated: true, user: { display_name: 'Ada Lovelace' } };
    render(<AccountSignIn />);

    expect(screen.getByText('Welcome back, Ada Lovelace')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign in with Google' })).not.toBeInTheDocument();
  });
});
