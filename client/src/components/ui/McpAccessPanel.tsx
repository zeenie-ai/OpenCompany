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

import { useEffect, useId, useRef, useState } from 'react';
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
import { useCopied } from '@/features/chat';
import { useCreateMcpAccessKey, useDeleteMcpAccessKey, useMcpAccessKeysQuery, type McpAccessKey } from '@/hooks/useMcpAccessKeys';
import { dayOfInstant } from '@/lib/format';

const QUIET = 'h-9 border-border-default px-3 text-fg-default';
/** Names of this computer: an address on one is reachable only from it. */
const THIS_COMPUTER = new Set(['localhost', '127.0.0.1', '[::1]']);

/** One value to copy out: the address, a key, or the header that carries it.
 *  It is shown whole and a click selects all of it, so it can be copied by
 *  hand where the page may not copy for the owner (one not served over
 *  https), which the row then says. */
function CopyRow({ label, value }: { label: string; value: string }) {
  const [copied, copy, failed] = useCopied();
  const name = label.toLowerCase();
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-fg-muted">{label}</span>
      <div className="flex items-start gap-2">
        <code className="min-w-0 flex-1 rounded-md border border-border-default bg-bg-panel px-2.5 py-2 font-mono text-xs text-fg-default select-all wrap-anywhere">
          {value}
        </code>
        <Button variant="quiet" className={QUIET} onClick={() => copy(value)} aria-label={copied ? `${name} copied` : `Copy ${name}`}>
          {copied ? <Check aria-hidden className="size-3.5" strokeWidth={1.9} /> : <Copy aria-hidden className="size-3.5" strokeWidth={1.9} />}
          {copied ? 'Copied' : 'Copy'}
        </Button>
      </div>
      {failed && (
        <p role="alert" className="text-xs text-destructive">
          This page can’t copy it for you. Select the text and copy it yourself.
        </p>
      )}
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

/** What the address needs before an app can use it, by where the app is. */
function reach(): string {
  if (THIS_COMPUTER.has(window.location.hostname)) {
    return 'This address works for apps on this computer, such as Claude Code, Codex, Cursor and VS Code. Apps that connect from the internet, such as Claude and ChatGPT, need OpenCompany on a public https address.';
  }
  return window.location.protocol === 'https:'
    ? 'Apps that connect from the internet, such as Claude and ChatGPT, need this address to be reachable from the internet.'
    : 'Apps that connect from the internet, such as Claude and ChatGPT, need this address to be https and reachable from the internet.';
}

export function McpAccessPanel() {
  const list = useMcpAccessKeysQuery();
  const create = useCreateMcpAccessKey();
  const remove = useDeleteMcpAccessKey();
  const [name, setName] = useState('');
  /** The key just made, shown until the owner makes another, removes it or leaves. */
  const [made, setMade] = useState<{ id: string; name: string; key: string } | null>(null);
  const [removing, setRemoving] = useState<McpAccessKey | null>(null);
  const headingId = useId();
  const nameId = useId();
  const helpId = useId();
  const madeId = useId();
  const nameRef = useRef<HTMLInputElement>(null);
  const madeRef = useRef<HTMLDivElement>(null);
  /** What had focus when the Remove dialog opened, and whether it removed. */
  const opener = useRef<HTMLElement | null>(null);
  const removed = useRef(false);

  // A new key takes focus: Make key, which had it, is disabled again, and
  // the key must not be missed.
  useEffect(() => {
    if (made) madeRef.current?.focus();
  }, [made]);

  const address = list.data ? `${window.location.origin}${list.data.path}` : '';
  const trimmed = name.trim();

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 rounded-card border border-border-default bg-bg-elevated p-4.5">
      <div className="flex flex-col gap-1">
        <h3 id={headingId} className="text-base font-semibold text-fg-default">
          Connect other apps
        </h3>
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
            <p className="text-xs text-pretty text-fg-muted">{reach()}</p>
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
                  setMade({ id: result.entry.id, name: result.entry.name, key: result.key });
                  setName('');
                },
              });
            }}
          >
            <Label htmlFor={nameId} className="text-sm font-medium text-fg-default">
              Name of the new key
            </Label>
            <p id={helpId} className="text-xs text-pretty text-fg-muted">
              Name it after the app that will use it. Messages that app sends show its name in your chat.
            </p>
            <div className="flex items-center gap-2">
              <Input
                ref={nameRef}
                id={nameId}
                aria-describedby={helpId}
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
            <div
              ref={madeRef}
              tabIndex={-1}
              role="group"
              aria-labelledby={madeId}
              className="flex flex-col gap-3 rounded-md border border-border-strong bg-bg-panel p-3.5 outline-none"
            >
              <p id={madeId} className="text-sm text-pretty text-fg-default">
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
        <AlertDialogContent
          onOpenAutoFocus={() => {
            opener.current = document.activeElement as HTMLElement | null;
            removed.current = false;
          }}
          onCloseAutoFocus={(event) => {
            // Radix gives focus back to a dialog's trigger, and this one has
            // none. After Remove the key's row is about to go, and its
            // button with it, so the name box takes focus.
            const next = removed.current ? nameRef.current : opener.current;
            if (!next?.isConnected) return;
            event.preventDefault();
            next.focus();
          }}
        >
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
                if (removing) {
                  removed.current = true;
                  remove.mutate(removing.id);
                  // Its key is gone: what was shown to copy opens nothing.
                  if (made?.id === removing.id) setMade(null);
                }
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
