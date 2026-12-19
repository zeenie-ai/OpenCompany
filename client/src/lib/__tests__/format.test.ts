import { describe, expect, it } from 'vitest';
import { dayOfInstant, monthDay, usd } from '../format';

describe('usd', () => {
  it('shows two decimals', () => {
    expect(usd(0.42)).toBe('$0.42');
    expect(usd(12)).toBe('$12.00');
  });

  it('rounds to the cent', () => {
    expect(usd(1.006)).toBe('$1.01');
  });

  it('says an amount under a cent is under a cent', () => {
    expect(usd(0.004)).toBe('<$0.01');
  });

  it('shows zero as zero', () => {
    expect(usd(0)).toBe('$0.00');
  });
});

describe('monthDay', () => {
  it('shows a server date as that month and day', () => {
    // The reader's locale decides the order ("Nov 1" or "1 Nov").
    const november1 = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' }).format(Date.UTC(2026, 10, 1));

    expect(monthDay('2026-11-01')).toBe(november1);
  });
});

describe('dayOfInstant', () => {
  // A day as the reader's locale writes it ("Dec 1" or "1 Dec"), from a date
  // in UTC, so the expectation does not go the function's own way.
  const written = (year: number, month: number, day: number, withYear = false) =>
    new Intl.DateTimeFormat(undefined, {
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
      ...(withYear ? ({ year: 'numeric' } as const) : {}),
    }).format(Date.UTC(year, month, day));
  const now = new Date(2026, 11, 19);

  it('shows the day of an instant in the reader’s own time zone', () => {
    // Half past midnight and half past eleven at night, the reader's time:
    // in every zone but UTC, one of the two is another day in UTC.
    expect(dayOfInstant(new Date(2026, 11, 1, 0, 30).toISOString(), now)).toBe(written(2026, 11, 1));
    expect(dayOfInstant(new Date(2026, 11, 1, 23, 30).toISOString(), now)).toBe(written(2026, 11, 1));
  });

  it('adds the year when it is not this one', () => {
    expect(dayOfInstant(new Date(2025, 11, 1, 12).toISOString(), now)).toBe(written(2025, 11, 1, true));
  });

  it('shows nothing for a time it cannot read', () => {
    expect(dayOfInstant('soon')).toBe('');
  });
});
