/**
 * Credentials catalogue fetch hook.
 *
 * Owns the 20 → 5000 provider catalogue. Follows the Phase 3 architecture
 * from `docs-internal/credentials_scaling/architecture.md`:
 *
 *   1. TanStack Query owns the server cache (`['credentialCatalogue']`).
 *   2. `idb-keyval` provides a warm-start persistence layer so the second
 *      app open is `< 50 ms` instead of a fresh WebSocket roundtrip.
 *   3. The hydration write is deferred via `requestIdleCallback` to avoid
 *      the 50-200 ms structured-clone main-thread block at app open.
 *   4. A server-side content-sha256 version hash lets us do conditional
 *      `since` fetches — if the catalogue is unchanged, the server returns
 *      `{unchanged: true}` and we keep using the cached data.
 *
 * The shell dialog store holds navigation intent only. The shared
 * CredentialsBrowser derives its filtered provider list from this cache;
 * search/category state stays local to its reusable CatalogLayout.
 *
 * See: `docs-internal/credentials_scaling/research_react_stack.md` for the
 * store-shape decision and runtime/memory traps this design avoids.
 */

import { useCallback, useEffect, useMemo, useRef } from 'react';
import { useQuery, useQueryClient, type QueryClient, type UseQueryResult } from '@tanstack/react-query';
import { get as idbGet, set as idbSet } from 'idb-keyval';

import { useWebSocket } from '../contexts/WebSocketContext';
import { EMPLOYEES_QUERY_KEY } from '../features/home/data/employeeCache';
import { makeDebouncedInvalidator } from '../lib/debouncedInvalidate';
import { queryKeys } from '../lib/queryConfig';

// ============================================================================
// Server-side shape (what the registry JSON actually contains)
// ============================================================================

/** Category metadata from credential_providers.json `categories` map. */
export interface ServerCategory {
  key: string;
  label: string;
  order: number;
}

/** Raw field descriptor from the JSON registry (no React / callable fields). */
export interface ServerFieldDef {
  key: string;
  label?: string;
  type?: 'string' | 'password';
  secret?: boolean;
  placeholder?: string;
  /** Initial value pre-populated when the user has nothing stored yet
      (e.g. canonical local-LLM Base URL — http://localhost:1234/v1).
      Distinct from `placeholder`: placeholder is a UI ghost-text hint;
      default actually fills the field so the user can click Fetch
      without typing. */
  default?: string;
  required?: boolean;
  /** Multi-line description shown under the input (e.g. why this field
      exists, where to find the value). Different from `placeholder` —
      this is always visible. */
  help?: string;
}

/** Raw status-row descriptor — uses a string `ok_field` instead of a callable. */
export interface ServerStatusRowDef {
  key: string;
  label: string;
  ok_field: string;
  true_text: string;
  false_text: string;
  warn?: boolean;
}

/** Raw action descriptor — disabled_when is a list of status field refs. */
export interface ServerActionDef {
  key: string;
  label: string;
  theme_color: string;
  disabled_when?: string[];
}

/** Raw QR config — uses string field refs instead of callables. */
export interface ServerQrDef {
  qr_field: string;
  is_connected_field: string;
  connected_title: string;
  connected_subtitle_static?: string;
  connected_subtitle_field?: string;
  connected_subtitle_fallback?: string;
  is_loading_fields?: string[];
  empty_text_no_key?: string;
  empty_text_running?: string;
  empty_text_stopped?: string;
  scan_text: string;
}

/** One saved row of a provider that holds several (named OpenAI-compatible
 *  endpoints). `ref` is the provider reference agents select; `base_url`
 *  is already redacted server-side. */
export interface ServerEndpointSummary {
  ref: string;
  label: string;
  base_url: string;
  kind: string;
  model_count: number;
}

/** One tool of a custom MCP connector, with the owner's settings for it. */
export interface ServerMcpTool {
  name: string;
  title: string | null;
  description: string;
  /** The server says the tool only reads; Ask first starts off for it. */
  read_only: boolean;
  /** False when no model could call the tool; `reason` says why. */
  usable: boolean;
  reason: string | null;
  /** Employees may use it. */
  enabled: boolean;
  /** A call waits for the owner while they ask first. */
  ask: boolean;
}

/** A custom MCP connector on its card (`kind: 'mcp'`, nodes/mcp/_credentials.py). */
export interface ServerMcpConnector {
  slug: string;
  /** The server's URL, without credentials. */
  address: string;
  transport: 'streamable_http' | 'sse';
  /** How it signs in; never the token or header value. */
  sign_in: { kind: 'none' | 'bearer' | 'header' | 'oauth'; header?: string };
  server: { name?: string; title?: string | null; version?: string };
  tools: ServerMcpTool[];
  /** What a refresh found, waiting for the owner to accept or discard. */
  pending: { added: string[]; removed: string[]; changed: string[]; instructions: boolean; read_at: string } | null;
  /** When the tools were last read. */
  read_at: string;
}

/** One entry as it appears in the `providers` array of the catalogue response. */
export interface ServerProviderConfig {
  id: string;
  name: string;
  /** Display name shown instead of `name` while the stored key is a Vertex / Agent Platform key (AQ. prefix). */
  vertex_display_name?: string;
  category: string;
  category_label: string;
  color: string;
  kind: 'apiKey' | 'oauth' | 'qrPairing' | 'email' | 'browserProfiles' | 'mcp' | 'mcpAdd';
  icon_ref?: string;
  fields?: ServerFieldDef[];
  ws?: { login: string; logout: string; status: string; device_login?: string; submit_code?: string };
  status_hook?: 'whatsapp' | 'android' | 'twitter' | 'google' | 'telegram' | 'microsoft';
  status_rows?: ServerStatusRowDef[];
  actions?: ServerActionDef[];
  qr?: ServerQrDef;
  validate_as?: string;
  callback_url?: string;
  instructions?: string;
  has_defaults?: boolean;
  has_rate_limits?: boolean;
  /** The services this connector's nodes book their calls under (pricing.json keys). */
  usage_services?: string[];
  /** Server-resolved: whether a key/token is stored in the credentials DB. */
  stored?: boolean;
  /** Connected account identifier (email or display name) for OAuth providers. */
  account_label?: string | null;
  /** Saved rows, for a provider that holds several (server-resolved). */
  endpoints?: ServerEndpointSummary[];
  sourceSupported?: boolean;
  sourceRequired?: boolean;
  unsupported_reason?: string;
  /** Server-resolved: the provider is usable right now. Equal to `stored`
   *  unless the provider declares a live check (WhatsApp's pairing, the
   *  IMAP/SMTP account's keys). */
  connected?: boolean;
  /** Shared Connectors category; declared by every shipped provider. */
  consumer_category?: string | null;
  /** More Connectors categories that list the same card (TypeSafe's Jev is
   *  a Developer card the AI category lists too). Only `consumer_category`
   *  says what the provider counts as, so such a card is never a chat model. */
  also_consumer_categories?: string[] | null;
  /** One short line for the Normal-mode Connectors card. */
  description?: string;
  /** Who makes the app, for the card's "by …" line. */
  publisher?: string;
  /** The card shows a verified mark (every built-in connector). */
  verified?: boolean;
  /** The provider runs on this computer (Ollama, LM Studio). */
  runs_locally?: boolean;
  /** A custom MCP connector's server and tools (`kind: 'mcp'`). */
  mcp?: ServerMcpConnector;
}

export interface CatalogueResponse {
  providers: ServerProviderConfig[];
  categories: ServerCategory[];
  /** Normal-mode Connectors categories (Messages, Organize, Business, AI). */
  consumer_categories?: ServerCategory[];
  version: string;
}

/** Conditional-fetch response when the client already has the current version. */
interface UnchangedResponse {
  unchanged: true;
  version: string;
  /** Narrowing marker — never present on CatalogueResponse. */
  providers?: never;
  categories?: never;
}

type WsResponse = CatalogueResponse | UnchangedResponse;

/** Type guard: true if the server returned the 304-style unchanged marker. */
function isUnchanged(response: WsResponse): response is UnchangedResponse {
  return 'unchanged' in response && response.unchanged === true;
}

// ============================================================================
// Constants
// ============================================================================

export const CATALOGUE_QUERY_KEY = ['credentialCatalogue'] as const;

// ============================================================================
// Debounced invalidation
//
// 8 broadcast handlers in WebSocketContext (api_key_status, whatsapp_status,
// twitter_oauth_complete, google_oauth_complete, google_status,
// telegram_status, credential_catalogue_updated, initial_status) all want to
// refetch the catalogue. During init-burst or multi-service reconnect, those
// fire within the same tick and would trigger N back-to-back roundtrips.
// Coalesce them onto a single invalidate at the trailing edge of a 300ms
// quiet window. Trailing-edge debounce so the freshest state always wins.
// ============================================================================

const CATALOGUE_INVALIDATE_DEBOUNCE_MS = 300;

const invalidateProviders = makeDebouncedInvalidator(CATALOGUE_QUERY_KEY, CATALOGUE_INVALIDATE_DEBOUNCE_MS);
const invalidateApprovals = makeDebouncedInvalidator(queryKeys.chatApprovals._def, CATALOGUE_INVALIDATE_DEBOUNCE_MS);
const invalidateTeam = makeDebouncedInvalidator(EMPLOYEES_QUERY_KEY, CATALOGUE_INVALIDATE_DEBOUNCE_MS);

/**
 * Request a catalogue refetch, coalesced across rapid bursts of broadcasts.
 * Replaces direct `queryClient.invalidateQueries({ queryKey: CATALOGUE_QUERY_KEY })`.
 * What else says which apps are connected goes with it: the cards that ask
 * for one, and the employees. Only the ones on screen are read.
 */
export function invalidateCatalogue(queryClient: QueryClient): void {
  invalidateProviders(queryClient);
  invalidateApprovals(queryClient);
  invalidateTeam(queryClient);
}

/** IDB key — we only store the current version, overwritten on each update. */
const IDB_STORAGE_KEY = 'credentials:catalogue:current';

/** Shape persisted to IndexedDB. Thin wrapper so we can bump format later. */
interface PersistedCatalogue {
  schemaVersion: 1;
  savedAt: number;
  catalogue: CatalogueResponse;
}

// ============================================================================
// Idle-callback helper (Safari fallback)
// ============================================================================

type IdleCallback = () => void;
type RequestIdleHandle = number | ReturnType<typeof setTimeout>;

function scheduleIdle(callback: IdleCallback): RequestIdleHandle {
  if (typeof window === 'undefined') {
    return setTimeout(callback, 0);
  }
  const ric = (window as unknown as {
    requestIdleCallback?: (cb: IdleCallback, opts?: { timeout: number }) => number;
  }).requestIdleCallback;
  if (typeof ric === 'function') {
    return ric(callback, { timeout: 2000 });
  }
  return setTimeout(callback, 0);
}

function cancelIdle(handle: RequestIdleHandle | null): void {
  if (handle === null) return;
  if (typeof window === 'undefined') {
    clearTimeout(handle as ReturnType<typeof setTimeout>);
    return;
  }
  const cic = (window as unknown as {
    cancelIdleCallback?: (handle: number) => void;
  }).cancelIdleCallback;
  if (typeof cic === 'function' && typeof handle === 'number') {
    cic(handle);
    return;
  }
  clearTimeout(handle as ReturnType<typeof setTimeout>);
}

// ============================================================================
// Persistence helpers
// ============================================================================

async function readPersistedCatalogue(): Promise<CatalogueResponse | null> {
  try {
    const raw = await idbGet<PersistedCatalogue>(IDB_STORAGE_KEY);
    if (!raw || raw.schemaVersion !== 1 || !raw.catalogue) return null;
    return raw.catalogue;
  } catch (err) {
    console.warn('[credentials] failed to read IDB cache', err);
    return null;
  }
}

async function writePersistedCatalogue(catalogue: CatalogueResponse): Promise<void> {
  try {
    const payload: PersistedCatalogue = {
      schemaVersion: 1,
      savedAt: Date.now(),
      catalogue,
    };
    await idbSet(IDB_STORAGE_KEY, payload);
  } catch (err) {
    console.warn('[credentials] failed to write IDB cache', err);
  }
}

// ============================================================================
// The hook
// ============================================================================

/**
 * Return shape of `useCatalogueQuery` — the TanStack Query result plus an
 * explicit `refresh()` helper. Modelled as an intersection type because
 * `UseQueryResult` is a discriminated union that cannot be `extend`ed.
 */
export type UseCatalogueQueryResult = UseQueryResult<CatalogueResponse, Error> & {
  /** Force-reload from the server, bypassing IDB and the staleTime. */
  refresh: () => Promise<void>;
};

/**
 * Fetch the credential catalogue with warm-start persistence.
 *
 * - Reads the previous session's snapshot from IndexedDB into the query
 *   cache on first mount (zero network; <50 ms warm start).
 * - Kicks off a background revalidate via WebSocket; if the server's
 *   version hash differs, replaces the cache and schedules an
 *   idle-callback persist write.
 * - Returns the standard TanStack Query shape plus a `refresh()` helper.
 */
export function useCatalogueQuery(): UseCatalogueQueryResult {
  const { sendRequest, isReady } = useWebSocket();
  return useCatalogueQueryCore(sendRequest, isReady);
}

type SendRequest = <T = any>(type: string, data?: Record<string, any>, timeoutMs?: number) => Promise<T>;

/**
 * The catalogue query without a context read, for callers that already
 * hold `sendRequest` / `isReady` from the stable `useWebSocketActions()`
 * (Normal mode), so they do not re-render on every broadcast the way a
 * `useWebSocket()` consumer does. Same cache, same persistence.
 */
export function useCatalogueQueryCore(sendRequest: SendRequest, isReady: boolean): UseCatalogueQueryResult {
  const queryClient = useQueryClient();
  const hydratedFromIdbRef = useRef(false);

  // Warm start: on first mount, hydrate the TanStack Query cache from IDB.
  // This runs synchronously (well, on first effect tick) so the UI renders
  // the cached catalogue instantly while the background fetch is in flight.
  useEffect(() => {
    if (hydratedFromIdbRef.current) return;
    hydratedFromIdbRef.current = true;

    let cancelled = false;
    void readPersistedCatalogue().then((cached) => {
      if (cancelled || !cached) return;
      const existing = queryClient.getQueryData<CatalogueResponse>(CATALOGUE_QUERY_KEY);
      if (existing) return; // server fetch already won
      queryClient.setQueryData<CatalogueResponse>(CATALOGUE_QUERY_KEY, cached);
    });

    return () => {
      cancelled = true;
    };
  }, [queryClient]);

  // Query function: WebSocket fetch with conditional since-based fetch.
  const queryFn = useCallback(async (): Promise<CatalogueResponse> => {
    const existing = queryClient.getQueryData<CatalogueResponse>(CATALOGUE_QUERY_KEY);
    const payload: Record<string, unknown> = {};
    if (existing?.version) payload.since = existing.version;

    const response = await sendRequest<WsResponse>('get_credential_catalogue', payload);

    if (isUnchanged(response)) {
      // Server returned 304-style unchanged → keep existing cache.
      if (existing) return existing;
      // Defensive fallback: server said unchanged but we have nothing — refetch.
      const full = await sendRequest<WsResponse>('get_credential_catalogue', {});
      if (isUnchanged(full)) {
        throw new Error('server returned unchanged on empty cache');
      }
      return full;
    }

    // response is CatalogueResponse here — type guard narrowed the union.
    return response;
  }, [queryClient, sendRequest]);

  const query = useQuery<CatalogueResponse, Error>({
    queryKey: CATALOGUE_QUERY_KEY,
    queryFn,
    // The catalogue changes rarely. We invalidate explicitly on the
    // `credential_catalogue_updated` WebSocket broadcast (not yet wired;
    // added in Phase A verification).
    staleTime: Infinity,
    gcTime: 10 * 60_000,
    // Only fetch once the WebSocket is actually connected. Prevents a
    // failed fetch during the initial reconnect window.
    enabled: isReady,
    // Placeholder so the first render can show the warm-start data.
    placeholderData: (prev) => prev,
  });

  // Idle persist: when the server cache updates, write it to IDB in an
  // idle callback so the 50-200 ms structured-clone write never blocks
  // first paint or user interaction.
  useEffect(() => {
    if (!query.data) return;
    const handle = scheduleIdle(() => {
      void writePersistedCatalogue(query.data as CatalogueResponse);
    });
    return () => cancelIdle(handle);
  }, [query.data]);

  const refresh = useCallback(async () => {
    await queryClient.invalidateQueries({ queryKey: CATALOGUE_QUERY_KEY });
  }, [queryClient]);

  return useMemo(() => ({ ...query, refresh }), [query, refresh]);
}

/**
 * Single-provider "is stored?" selector derived from the catalogue.
 *
 * Replaces the retired ``apiKeyStatuses[id].hasKey`` duplication —
 * `provider.stored` on the server-driven catalogue is the canonical
 * answer (computed from `auth_service.has_valid_key` on every catalogue
 * read). Consumers re-render only when this provider's `stored` flag
 * actually flips, not on every credential mutation, because TanStack
 * Query produces a new array reference per refetch and React's
 * referential-equality short-circuits the boolean derivation.
 */
export function useProviderStored(providerId: string | null | undefined): boolean {
  const { data } = useCatalogueQuery();
  if (!providerId || !data?.providers) return false;
  return Boolean(data.providers.find((p) => p.id === providerId)?.stored);
}

/**
 * Count of providers with a stored credential (any kind — API key,
 * OAuth, paired QR). Read from the catalogue's `stored` flag.
 */
export function useStoredProviderCount(): number {
  const { data } = useCatalogueQuery();
  if (!data?.providers) return 0;
  return data.providers.filter((p) => p.stored).length;
}

/**
 * A key that changes whenever what a model picker can offer changes: which
 * providers have a stored credential, and each saved named endpoint with its
 * model count. A count of stored providers misses a second endpoint, because
 * the provider holding it is already stored.
 */
export function storedCredentialSignature(providers: ReadonlyArray<ServerProviderConfig> | undefined): string {
  if (!providers) return '';
  return providers
    .filter((p) => p.stored)
    .map((p) => [p.id, ...(p.endpoints ?? []).map((e) => `${e.ref}:${e.model_count}`)].join(','))
    .join('|');
}

export function useStoredCredentialSignature(): string {
  const { data } = useCatalogueQuery();
  return storedCredentialSignature(data?.providers);
}
