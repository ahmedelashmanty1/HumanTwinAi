/**
 * HumanTwin API client. Types come from `schema.d.ts`, generated from the backend's OpenAPI schema by
 * `npm run generate:api` (scripts/generate_api_client.sh). One source of truth for request and response types.
 */
import createClient from 'openapi-fetch';

import type { components, paths } from './schema';

export type { components, paths };
export type Health = components['schemas']['HealthOut'];
export type ServiceStatus = components['schemas']['ServiceStatus'];
export type JobOut = components['schemas']['JobOut'];
export type ApiErrorBody = components['schemas']['ErrorBody'];

export function createApiClient(baseUrl: string, fetchImpl?: typeof fetch) {
  return createClient<paths>({ baseUrl, ...(fetchImpl ? { fetch: fetchImpl } : {}) });
}

export type ApiClient = ReturnType<typeof createApiClient>;

/** Random key for the Idempotency-Key header (CI02): reuse the same key when retrying the same request. */
export function newIdempotencyKey(): string {
  const bytes = new Uint8Array(16);
  if (globalThis.crypto?.getRandomValues) {
    globalThis.crypto.getRandomValues(bytes);
  } else {
    for (let i = 0; i < bytes.length; i++) bytes[i] = Math.floor(Math.random() * 256);
  }
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}
