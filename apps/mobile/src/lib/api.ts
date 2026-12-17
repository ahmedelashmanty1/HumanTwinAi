import { createApiClient, type Health } from '@humantwin/api-client';
import { useQuery } from '@tanstack/react-query';

import { resolveApiBaseUrl } from './apiBase';

export const apiBaseUrl = resolveApiBaseUrl();
export const api = createApiClient(apiBaseUrl);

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
