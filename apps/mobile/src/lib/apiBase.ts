import Constants from 'expo-constants';

/**
 * Where the phone finds the API.
 * 1. EXPO_PUBLIC_API_URL if set (e.g. http://192.168.1.20:8000).
 * 2. Otherwise the Mac that serves the JavaScript bundle: Expo's hostUri carries its LAN IP, so a real phone on
 *    the same Wi-Fi reaches the API on port 8000 of that Mac with no configuration.
 * 3. Fallback for simulators and web: localhost.
 */
export function resolveApiBaseUrl(
  envUrl: string | undefined = process.env.EXPO_PUBLIC_API_URL,
  hostUri: string | undefined = Constants.expoConfig?.hostUri,
): string {
  if (envUrl && /^https?:\/\//.test(envUrl)) return envUrl.replace(/\/+$/, '');
  const host = hostUri?.split(':')[0];
  if (host) return `http://${host}:8000`;
  return 'http://localhost:8000';
}
