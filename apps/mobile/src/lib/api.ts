import { createApiClient, type ApiErrorBody, type Health } from '@humantwin/api-client';
import { useQuery } from '@tanstack/react-query';

import { resolveApiBaseUrl } from './apiBase';
import { createAuthFetch } from './authFetch';
import { saveTokens, type StoredTokens } from './tokens';

export const apiBaseUrl = resolveApiBaseUrl();

/** The current tokens, in memory for fast access; persisted by saveTokens. */
let current: StoredTokens | null = null;
let signedOutListener: () => void = () => {};

export const session = {
  get: () => current,
  set: async (tokens: StoredTokens | null) => {
    current = tokens;
    await saveTokens(tokens);
  },
  onSignedOut: () => signedOutListener(),
  listen: (fn: () => void) => {
    signedOutListener = fn;
  },
};

export const api = createApiClient(apiBaseUrl, createAuthFetch(apiBaseUrl, session));

/** Message to show for an API error body, or a plain fallback (never a stack trace or raw response). */
export function errorMessage(error: unknown, fallback = 'Something went wrong. Try again.'): string {
  if (error && typeof error === 'object' && 'message' in error && typeof (error as ApiErrorBody).message === 'string')
    return (error as ApiErrorBody).message;
  return fallback;
}

export type ApiFailure = Error & { status?: number; code?: string; field?: string };

/** Turn an openapi-fetch result into data or a thrown Error that carries the API's message and field. */
export function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || result.data === undefined) {
    const err: ApiFailure = new Error(errorMessage(result.error));
    err.status = result.response.status;
    err.code = (result.error as ApiErrorBody | undefined)?.code ?? undefined;
    err.field = (result.error as ApiErrorBody | undefined)?.field ?? undefined;
    throw err;
  }
  return result.data;
}

const TIMEOUT_MS = 8000;

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  signal?.addEventListener('abort', () => controller.abort());
  try {
    const { data, error } = await api.GET('/api/v1/health', { signal: controller.signal });
    if (error || !data) throw new Error('The API answered without health data.');
    return data;
  } finally {
    clearTimeout(timer);
  }
}

export function useHealth() {
  return useQuery({
    queryKey: ['health'],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: 1,
    refetchInterval: 30_000,
  });
}
