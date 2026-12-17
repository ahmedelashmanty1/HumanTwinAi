import { describe, expect, it, jest } from '@jest/globals';

import { createAuthFetch, type TokenStore } from '@/lib/authFetch';
import type { StoredTokens } from '@/lib/tokens';

function setup(responses: Record<string, (req: Request) => Response>) {
  let tokens: StoredTokens | null = { access: 'old-access', refresh: 'old-refresh' };
  const signedOut = jest.fn();
  const store: TokenStore = {
    get: () => tokens,
    set: async (t) => {
      tokens = t;
    },
    onSignedOut: signedOut,
  };
  const calls: { url: string; auth: string | null }[] = [];
  const fake = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const req = input instanceof Request ? input : new Request(String(input), init);
    calls.push({ url: req.url, auth: req.headers.get('Authorization') });
    const path = new URL(req.url).pathname;
    return responses[path](req);
  }) as typeof fetch;
  return { authFetch: createAuthFetch('http://api.test', store, fake), calls, signedOut, tokens: () => tokens };
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('authFetch', () => {
  it('sends the access token', async () => {
    const t = setup({ '/api/v1/profile': () => json(200, {}) });
    await t.authFetch('http://api.test/api/v1/profile');
    expect(t.calls[0].auth).toBe('Bearer old-access');
  });

  it('refreshes once on 401 and retries with the new token, body included', async () => {
    const t = setup({
      '/api/v1/profile': (req) =>
        req.headers.get('Authorization') === 'Bearer new-access' ? json(200, { ok: true }) : json(401, {}),
      '/api/v1/auth/refresh': () => json(200, { access_token: 'new-access', refresh_token: 'new-refresh' }),
    });
    const r = await t.authFetch('http://api.test/api/v1/profile', { method: 'PUT', body: '{"a":1}' });
    expect(r.status).toBe(200);
    expect(t.tokens()).toEqual({ access: 'new-access', refresh: 'new-refresh' });
    expect(t.calls.map((c) => new URL(c.url).pathname)).toEqual([
      '/api/v1/profile',
      '/api/v1/auth/refresh',
      '/api/v1/profile',
    ]);
  });

  it('shares one refresh between requests that fail together', async () => {
    const t = setup({
      '/api/v1/profile': (req) =>
        req.headers.get('Authorization') === 'Bearer new-access' ? json(200, {}) : json(401, {}),
      '/api/v1/twin': (req) =>
        req.headers.get('Authorization') === 'Bearer new-access' ? json(200, {}) : json(401, {}),
      '/api/v1/auth/refresh': () => json(200, { access_token: 'new-access', refresh_token: 'new-refresh' }),
    });
    const [a, b] = await Promise.all([
      t.authFetch('http://api.test/api/v1/profile'),
      t.authFetch('http://api.test/api/v1/twin'),
    ]);
    expect([a.status, b.status]).toEqual([200, 200]);
    expect(t.calls.filter((c) => c.url.endsWith('/auth/refresh'))).toHaveLength(1);
  });

  it('signs out when the refresh token is refused', async () => {
    const t = setup({
      '/api/v1/profile': () => json(401, {}),
      '/api/v1/auth/refresh': () => json(401, { code: 'unauthorized' }),
    });
    const r = await t.authFetch('http://api.test/api/v1/profile');
    expect(r.status).toBe(401);
    expect(t.tokens()).toBeNull();
    expect(t.signedOut).toHaveBeenCalledTimes(1);
  });
});
