/**
 * The MCP server panel: how an outside app (Claude, ChatGPT, Cursor, any
 * app that speaks MCP) connects to talk to the owner's employees.
 *
 * It shows the server's address, the owner's access keys, and makes and
 * removes keys. A key is shown once, when it is made: the server keeps only
 * its hash (server `services/mcp_server/`). Nothing can connect without a
 * key, so an owner who has made none has nothing switched on.
 *
 * One component for both modes. Home mounts it in Settings > MCP server and
 * Dev in its Settings panel, unchanged.
 */

import { useState } from 'react';
import { Check, Copy } from 'lucide-react';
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
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Skeleton } from '@/components/ui/skeleton';
import { useCreateMcpAccessKey, useDeleteMcpAccessKey, useMcpAccessKeysQuery, type McpAccessKey } from '@/hooks/useMcpAccessKeys';
import { dayOfInstant } from '@/lib/format';

const QUIET = 'h-9 border-border-default px-3 text-fg-default';
/** How long a Copy button says it copied. */
const COPIED_MS = 1600;
/** Names of this computer: an address on one is reachable only from it. */
const THIS_COMPUTER = new Set(['localhost', '127.0.0.1', '[::1]']);

function CopyButton({ text, label }: { text: string; label: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="quiet"
      className={QUIET}
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(
          () => {
            setCopied(true);
            window.setTimeout(() => setCopied(false), COPIED_MS);
          },
          () => undefined,
        );
      }}
      aria-label={copied ? `${label} copied` : `Copy ${label}`}
    >
      {copied ? <Check aria-hidden className="size-3.5" strokeWidth={1.9} /> : <Copy aria-hidden className="size-3.5" strokeWidth={1.9} />}
      {copied ? 'Copied' : 'Copy'}
    </Button>
  );
}

/** One value to copy out: the address, a key, or the header that carries it. */
function CopyRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-fg-muted">{label}</span>
      <div className="flex items-center gap-2">
        <code className="min-w-0 flex-1 truncate rounded-md border border-border-default bg-bg-panel px-2.5 py-2 font-mono text-xs text-fg-default">
          {value}
        </code>
        <CopyButton text={value} label={label.toLowerCase()} />
      </div>
    </div>
  );
}

function KeyRow({ entry, onRemove }: { entry: McpAccessKey; onRemove: () => void }) {
  const made = entry.createdAt ? dayOfInstant(entry.createdAt) : '';
  const lastUsed = entry.lastUsedAt ? dayOfInstant(entry.lastUsedAt) : '';
  const used = lastUsed ? `Last used ${lastUsed}` : 'Not used yet';
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      <div className="flex min-w-0 flex-col gap-0.5">
        <span className="truncate text-sm font-medium text-fg-default">{entry.name}</span>
        <span className="truncate text-xs text-fg-muted">
          <span className="font-mono">{entry.shown}…</span>
          {made ? ` · Made ${made}` : ''} · {used}
        </span>
      </div>
      <Button variant="quiet" className={QUIET} onClick={onRemove} aria-label={`Remove the key ${entry.name}`}>
        Remove
      </Button>
    </li>
  );
}

export function McpAccessPanel() {
  const list = useMcpAccessKeysQuery();
  const create = useCreateMcpAccessKey();
  const remove = useDeleteMcpAccessKey();
  const [name, setName] = useState('');
  /** The key just made, shown until the owner makes another or leaves. */
  const [made, setMade] = useState<{ name: string; key: string } | null>(null);
  const [removing, setRemoving] = useState<McpAccessKey | null>(null);

  const address = list.data ? `${window.location.origin}${list.data.path}` : '';
  const local = THIS_COMPUTER.has(window.location.hostname);
  const trimmed = name.trim();

  return (
    <section aria-label="MCP server" className="flex flex-col gap-4 rounded-card border border-border-default bg-bg-elevated p-4.5">
      <div className="flex flex-col gap-1">
        <h3 className="text-base font-semibold text-fg-default">Connect other apps</h3>
        <p className="text-sm text-pretty text-fg-muted">
          Let Claude, ChatGPT, Cursor and other apps that speak MCP talk to your employees. A connected app can list your
          employees that have Talk on, send them messages as you, and read their answers. It can’t approve anything for
          you, or start or stop an employee. Your employees take its messages as yours, so give a key only to an app
          you trust.
        </p>
      </div>

      {list.isPending && <Skeleton className="h-9 w-full" />}
      {list.isError && !list.data && <p className="text-sm text-fg-muted">The MCP server’s keys can’t be read right now.</p>}

      {list.data && (
        <>
          <div className="flex flex-col gap-2">
            <CopyRow label="Server address" value={address} />
            <p className="text-xs text-pretty text-fg-muted">
              {local
                ? 'This address works for apps on this computer, such as Claude Code, Codex, Cursor and VS Code. Apps that connect from the internet, such as Claude and ChatGPT, need OpenCompany on a public https address.'
                : 'Apps that connect from the internet, such as Claude and ChatGPT, need this address to be https and reachable from the internet.'}
            </p>
          </div>

          <div className="flex flex-col gap-2 border-t border-border-default pt-4">
            <span className="text-sm font-medium text-fg-default">Access keys</span>
            {list.data.keys.length === 0 ? (
              <p className="text-sm text-fg-muted">No keys yet. Nothing can connect until you make one.</p>
            ) : (
              <ul aria-label="Access keys" className="flex flex-col divide-y divide-border-default">
                {list.data.keys.map((entry) => (
                  <KeyRow key={entry.id} entry={entry} onRemove={() => setRemoving(entry)} />
                ))}
              </ul>
            )}
          </div>

          <form
            className="flex flex-col gap-2 border-t border-border-default pt-4"
            onSubmit={(event) => {
              event.preventDefault();
              if (!trimmed || create.isPending) return;
              create.mutate(trimmed, {
                onSuccess: (result) => {
                  setMade({ name: result.entry.name, key: result.key });
                  setName('');
                },
              });
            }}
          >
            <Label htmlFor="mcp-access-key-name" className="text-sm font-medium text-fg-default">
              New key
            </Label>
            <p className="text-xs text-pretty text-fg-muted">
              Name it after the app that will use it. Messages that app sends show its name in your chat.
            </p>
            <div className="flex items-center gap-2">
              <Input
                id="mcp-access-key-name"
                value={name}
                onChange={(event) => setName(event.target.value)}
                placeholder="Claude"
                autoComplete="off"
                className="h-9"
              />
              <Button type="submit" variant="quiet" className={QUIET} disabled={!trimmed || create.isPending}>
                Make key
              </Button>
            </div>
            {create.isError && (
              <p role="alert" className="text-xs text-destructive">
                {create.error.message}
              </p>
            )}
          </form>

          {made && (
            <div role="status" className="flex flex-col gap-3 rounded-md border border-border-strong bg-bg-panel p-3.5">
              <p className="text-sm text-pretty text-fg-default">
                The key for {made.name}. Copy it now: it can’t be shown again.
              </p>
              <CopyRow label="Key" value={made.key} />
              <CopyRow label="Header to send" value={`Authorization: Bearer ${made.key}`} />
              <p className="text-xs text-pretty text-fg-muted">
                In the app you are connecting, add a custom MCP server (in Claude, a custom connector) with the server
                address above, and give it this key as a bearer token or as the header.
              </p>
            </div>
          )}
        </>
      )}

      {remove.isError && (
        <p role="alert" className="text-xs text-destructive">
          The key wasn’t removed. Try again.
        </p>
      )}

      <AlertDialog open={removing !== null} onOpenChange={(open) => !open && setRemoving(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Remove the key {removing?.name}?</AlertDialogTitle>
            <AlertDialogDescription>
              The app that uses it can’t talk to your employees any more. To connect it again, make a new key.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Keep it</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (removing) remove.mutate(removing.id);
                setRemoving(null);
              }}
            >
              Remove
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}

export default McpAccessPanel;
