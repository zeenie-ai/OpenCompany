/**
 * The account card (AccountCard): whose opencompany.sh account this copy of
 * the app is signed in to, with Sign out behind a question. It shows nothing
 * in an install that does not ask for the account sign-in, or while nobody
 * is signed in.
 */

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import type { AccountStatus } from '@/contexts/AuthContext';

const SIGNED_IN: AccountStatus = {
  required: true,
  signed_in: true,
  user: { name: 'Ada Lovelace', email: 'ada@example.com', picture: 'https://pictures.example/ada.png' },
  notice: null,
  attempt: null,
  message: null,
};

let auth: { account: AccountStatus | null; logout: ReturnType<typeof vi.fn>; logoutError: string | null };

vi.mock('@/contexts/AuthContext', () => ({ useAuth: () => auth }));

import { AccountCard } from '../AccountCard';

beforeEach(() => {
  auth = { account: SIGNED_IN, logout: vi.fn(async () => {}), logoutError: null };
});

describe('the account card', () => {
  it('shows the account this copy of the app is signed in to', () => {
    const { container } = render(<AccountCard />);

    expect(screen.getByText('Ada Lovelace')).toBeInTheDocument();
    expect(screen.getByText('ada@example.com · signed in with Google')).toBeInTheDocument();
    expect(container.querySelector('img')).toHaveAttribute('src', 'https://pictures.example/ada.png');
  });

  it('shows the email alone when the account has no name, and an initial without a picture', () => {
    auth.account = { ...SIGNED_IN, user: { name: '', email: 'ada@example.com', picture: '' } };
    const { container } = render(<AccountCard />);

    expect(screen.getByText('ada@example.com')).toBeInTheDocument();
    expect(screen.getByText('Signed in with Google')).toBeInTheDocument();
    expect(container.querySelector('img')).toBeNull();
  });

  it('asks before signing out', () => {
    render(<AccountCard />);

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    expect(screen.getByRole('alertdialog', { name: 'Sign out of OpenCompany on this computer?' })).toBeInTheDocument();
    expect(auth.logout).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Not now' }));
    expect(auth.logout).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
    fireEvent.click(screen.getAllByRole('button', { name: 'Sign out' }).at(-1)!);
    expect(auth.logout).toHaveBeenCalledTimes(1);
  });

  it('says when signing out could not be confirmed', () => {
    auth.logoutError = 'Logout may not have completed (HTTP 500). Reload to confirm.';
    render(<AccountCard />);

    expect(screen.getByRole('alert')).toHaveTextContent('Logout may not have completed');
  });

  it.each([
    ['an install that does not ask', null],
    ['nobody signed in', { ...SIGNED_IN, signed_in: false, user: null }],
  ])('shows nothing for %s', (_case, account) => {
    auth.account = account;
    const { container } = render(<AccountCard />);

    expect(container).toBeEmptyDOMElement();
  });
});
