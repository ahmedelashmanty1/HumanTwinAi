import { describe, expect, it } from '@jest/globals';
import { resolveApiBaseUrl } from '@/lib/apiBase';

describe('resolveApiBaseUrl', () => {
  it('uses EXPO_PUBLIC_API_URL when set, without a trailing slash', () => {
    expect(resolveApiBaseUrl('http://192.168.1.20:8000/', '10.0.0.5:8081')).toBe('http://192.168.1.20:8000');
  });

  it('uses the Mac that serves the bundle when no URL is set', () => {
    expect(resolveApiBaseUrl(undefined, '192.168.1.42:8081')).toBe('http://192.168.1.42:8000');
  });

  it('ignores a value that is not a URL', () => {
    expect(resolveApiBaseUrl('not-a-url', '192.168.1.42:8081')).toBe('http://192.168.1.42:8000');
  });

  it('falls back to localhost', () => {
    expect(resolveApiBaseUrl(undefined, undefined)).toBe('http://localhost:8000');
  });
});
