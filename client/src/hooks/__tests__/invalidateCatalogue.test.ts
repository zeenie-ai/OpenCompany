/** A change of connection: the catalogue, the cards that ask for an app and
 *  the employees are read again, once per burst; other chat data is not. */
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { QueryClient } from '@tanstack/react-query';
import { chatApprovalsKey } from '@/features/chat/data/approvals';
import { EMPLOYEES_QUERY_KEY, employeeDetailKey } from '@/features/home/data/employeeCache';
import { queryKeys } from '@/lib/queryConfig';
import { CATALOGUE_QUERY_KEY, invalidateCatalogue } from '../useCatalogueQuery';

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

it('refreshes everything that says which apps are connected', () => {
  const client = new QueryClient();
  const thread = queryKeys.chatThread.bySession('w1').queryKey;
  const connected = [CATALOGUE_QUERY_KEY, chatApprovalsKey('w1'), EMPLOYEES_QUERY_KEY, employeeDetailKey('w1')];
  for (const key of [...connected, thread]) client.setQueryData(key, []);

  invalidateCatalogue(client);
  vi.advanceTimersByTime(200);
  invalidateCatalogue(client);
  vi.advanceTimersByTime(299);
  expect(connected.map((key) => client.getQueryState(key)?.isInvalidated)).toEqual([false, false, false, false]);
  vi.advanceTimersByTime(1);
  expect(connected.map((key) => client.getQueryState(key)?.isInvalidated)).toEqual([true, true, true, true]);
  expect(client.getQueryState(thread)?.isInvalidated).toBe(false);
  client.clear();
});
