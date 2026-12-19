/**
 * The owner's access keys for the MCP server: what an outside app (Claude,
 * ChatGPT, Cursor) presents to talk to their employees (server
 * `services/mcp_server/handlers.py`).
 *
 * `useMcpAccessKeysQuery()` lists them with the path of the MCP endpoint
 * (`list_mcp_access_keys`). A key itself is never in the list: the server
 * keeps only its hash.
 * `useCreateMcpAccessKey()` makes one (`create_mcp_access_key`) and returns
 * the key, readable that once; a name the server refuses is the error's
 * message, in the server's words, and any other failure is one plain line.
 * `useDeleteMcpAccessKey()` removes one (`delete_mcp_access_key`).
 * Both read the list again.
 */

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { z } from 'zod';
import { useWebSocketActions } from '@/contexts/WebSocketContext';

export const MCP_ACCESS_KEYS_QUERY_KEY = ['mcpAccessKeys'] as const;

const keySchema = z
  .object({
    id: z.string(),
    name: z.string(),
    shown: z.string(),
    created_at: z.string().nullable().catch(null),
    last_used_at: z.string().nullable().catch(null),
  })
  .transform((row) => ({
    id: row.id,
    name: row.name,
    /** The key's first characters, to tell keys apart. */
    shown: row.shown,
    createdAt: row.created_at,
    lastUsedAt: row.last_used_at,
  }));

export type McpAccessKey = z.output<typeof keySchema>;

const listSchema = z.object({ keys: z.array(keySchema), path: z.string() });
const createdSchema = z.object({ key: z.string().min(1), entry: keySchema });

export interface McpAccessKeys {
  keys: McpAccessKey[];
  /** Where the MCP endpoint is served, to join to the app's own address. */
  path: string;
}

interface Reply {
  success?: boolean;
  error?: string;
  detail?: string;
}

/** Said when a key could not be made and the server gave no reason of its own. */
const NOT_MADE = 'The key couldn’t be made. Try again.';

export function useMcpAccessKeysQuery() {
  const { sendRequest, isReady } = useWebSocketActions();
  return useQuery<McpAccessKeys, Error>({
    queryKey: MCP_ACCESS_KEYS_QUERY_KEY,
    enabled: isReady,
    // The apps that hold a key write when it was last used, with this panel
    // closed, and nothing tells the app: read again on every mount.
    refetchOnMount: 'always',
    staleTime: 0,
    queryFn: async () => {
      const reply = await sendRequest<Reply>('list_mcp_access_keys', {});
      if (reply?.success === false) throw new Error(reply.error || 'read_failed');
      return listSchema.parse(reply);
    },
  });
}

export function useCreateMcpAccessKey() {
  const { sendRequest } = useWebSocketActions();
  const queryClient = useQueryClient();
  return useMutation<{ key: string; entry: McpAccessKey }, Error, string>({
    // The result holds the key: it is dropped once nothing shows it.
    gcTime: 0,
    mutationFn: async (name) => {
      let reply: Reply;
      try {
        reply = await sendRequest<Reply>('create_mcp_access_key', { name });
      } catch {
        throw new Error(NOT_MADE);
      }
      if (reply?.success === false) throw new Error(reply.detail || NOT_MADE);
      const made = createdSchema.safeParse(reply);
      if (!made.success) throw new Error(NOT_MADE);
      return made.data;
    },
    // After a failure too: a request that got no answer may have made a key,
    // which then shows in the list, to remove.
    onSettled: () => queryClient.invalidateQueries({ queryKey: MCP_ACCESS_KEYS_QUERY_KEY }),
  });
}

export function useDeleteMcpAccessKey() {
  const { sendRequest } = useWebSocketActions();
  const queryClient = useQueryClient();
  return useMutation<void, Error, string>({
    mutationFn: async (id) => {
      const reply = await sendRequest<Reply>('delete_mcp_access_key', { id });
      // One that is already gone is removed as far as the owner cares.
      if (reply?.success === false && reply.error !== 'not_found') throw new Error(reply.error || 'delete_failed');
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: MCP_ACCESS_KEYS_QUERY_KEY }),
  });
}
