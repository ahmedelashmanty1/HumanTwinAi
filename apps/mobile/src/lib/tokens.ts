/**
 * Token storage. On the phone, Expo SecureStore (Keychain / Android Keystore). The web preview keeps tokens in
 * memory only, so a page reload signs out: tokens never go to localStorage.
 */
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';

export type StoredTokens = { access: string; refresh: string };

const KEY = 'humantwin.tokens';
let memory: StoredTokens | null = null;
const native = Platform.OS !== 'web';

export async function loadTokens(): Promise<StoredTokens | null> {
  if (!native) return memory;
  try {
    const raw = await SecureStore.getItemAsync(KEY);
    return raw ? (JSON.parse(raw) as StoredTokens) : null;
  } catch {
    return null;
  }
}

export async function saveTokens(tokens: StoredTokens | null): Promise<void> {
  memory = tokens;
  if (!native) return;
  if (tokens) await SecureStore.setItemAsync(KEY, JSON.stringify(tokens));
  else await SecureStore.deleteItemAsync(KEY);
}
