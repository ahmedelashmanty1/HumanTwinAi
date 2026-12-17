/**
 * fetch with sign-in: adds the access token, and on a 401 swaps the refresh token for a new pair once (shared by
 * all requests that fail at the same moment) and retries. If the refresh fails, the session has ended.
 */
import type { StoredTokens } from './tokens';

export type TokenStore = {
  get: () => StoredTokens | null;
  set: (tokens: StoredTokens | null) => Promise<void>;
  onSignedOut: () => void;
};

export function createAuthFetch(baseUrl: string, store: TokenStore, fetchImpl: typeof fetch = fetch) {
  let refreshing: Promise<boolean> | null = null;

  async function refresh(): Promise<boolean> {
    const current = store.get();
    if (!current) return false;
    try {
      const r = await fetchImpl(`${baseUrl}/api/v1/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: current.refresh }),
      });
      if (!r.ok) {
        if (r.status === 401) {
          await store.set(null);
          store.onSignedOut();
        }
        return false;
      }
      const body = (await r.json()) as { access_token: string; refresh_token: string };
      await store.set({ access: body.access_token, refresh: body.refresh_token });
      return true;
    } catch {
      return false; // offline: keep the tokens, the request fails and can be retried
    }
  }

  function withToken(request: Request): Request {
    const tokens = store.get();
    const headers = new Headers(request.headers);
    if (tokens) headers.set('Authorization', `Bearer ${tokens.access}`);
    return new Request(request, { headers });
  }

  return async function authFetch(input: RequestInfo | URL, init?: RequestInit): Promise<Response> {
    const original = new Request(input, init);
    const backup = original.clone(); // a body can be read only once; keep a copy for the retry
    const response = await fetchImpl(withToken(original));
    if (response.status !== 401 || !store.get() || original.url.includes('/api/v1/auth/')) return response;
    refreshing ??= refresh().finally(() => {
      refreshing = null;
    });
    return (await refreshing) ? fetchImpl(withToken(backup)) : response;
  };
}
