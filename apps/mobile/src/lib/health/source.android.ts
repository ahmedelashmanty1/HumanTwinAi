/** Android: Health Connect (steps, sleep, exercise, weight; read only). Samsung Health, Fitbit and others write to it. */
import { isRunningInExpoGo } from 'expo';

import { daysBetween, exerciseKind, exerciseSample, present, sleepSample, stepsSample, weightSample } from './convert';
import type { HealthSource, Sample } from './types';

type Lib = typeof import('react-native-health-connect');
/** Loaded only when used: the native part does not exist in Expo Go, where loading it would stop the app. */
// eslint-disable-next-line @typescript-eslint/no-require-imports
const lib = (): Lib => require('react-native-health-connect');

const TYPES = ['Steps', 'SleepSession', 'ExerciseSession', 'Weight'] as const;
const APPS: Record<string, string> = {
  'com.sec.android.app.shealth': 'Samsung Health',
  'com.google.android.apps.fitness': 'Google Fit',
  'com.fitbit.FitbitMobile': 'Fitbit',
  android: 'this phone',
};
const app = (id: string | undefined) => (id ? (APPS[id] ?? id) : null);

async function all<T extends 'SleepSession' | 'ExerciseSession' | 'Weight'>(type: T, from: Date, to: Date) {
  const timeRangeFilter = { operator: 'between' as const, startTime: from.toISOString(), endTime: to.toISOString() };
  const out = [];
  let pageToken: string | undefined;
  do {
    const page = await lib().readRecords(type, { timeRangeFilter, pageToken });
    out.push(...page.records);
    pageToken = page.pageToken;
  } while (pageToken);
  return out;
}

async function granted(): Promise<Set<string>> {
  const list = await lib().getGrantedPermissions();
  return new Set(list.filter((p) => p.accessType === 'read').map((p) => p.recordType));
}

export const healthSource: HealthSource = {
  platform: 'health_connect',
  name: 'Health Connect',
  settingsHint: 'To change what is shared, open Health Connect in the phone’s settings, then App permissions.',

  async status() {
    if (isRunningInExpoGo()) return 'unsupported';
    const { getSdkStatus, SdkAvailabilityStatus } = lib();
    const s = await getSdkStatus();
    if (s === SdkAvailabilityStatus.SDK_AVAILABLE) return 'ready';
    return s === SdkAvailabilityStatus.SDK_UNAVAILABLE_PROVIDER_UPDATE_REQUIRED ? 'missing' : 'unsupported';
  },

  async connect() {
    await lib().initialize();
    await lib().requestPermission(TYPES.map((recordType) => ({ accessType: 'read', recordType })));
    return (await granted()).size > 0;
  },

  async read(from, to) {
    await lib().initialize();
    const may = await granted();
    const out: (Sample | null)[] = [];
    if (may.has('Steps')) {
      for (const day of daysBetween(from, to)) {
        const next = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1);
        const end = next > to ? to : next;
        // Health Connect's own total: steps counted by both a phone and a watch are not added twice
        const total = await lib().aggregateRecord({
          recordType: 'Steps',
          timeRangeFilter: { operator: 'between', startTime: day.toISOString(), endTime: end.toISOString() },
        });
        out.push(stepsSample(day, total.COUNT_TOTAL, app(total.dataOrigins[0]), to));
      }
    }
    if (may.has('Weight'))
      for (const r of await all('Weight', from, to))
        out.push(weightSample(r.metadata?.id ?? `weight:${r.time}`, new Date(r.time), r.weight.inKilograms, app(r.metadata?.dataOrigin))); // prettier-ignore
    if (may.has('SleepSession'))
      for (const r of await all('SleepSession', from, to))
        out.push(sleepSample(r.metadata?.id ?? `sleep:${r.startTime}`, new Date(r.startTime), new Date(r.endTime), app(r.metadata?.dataOrigin))); // prettier-ignore
    if (may.has('ExerciseSession')) {
      const names = Object.fromEntries(Object.entries(lib().ExerciseType).map(([name, n]) => [n, name]));
      for (const r of await all('ExerciseSession', from, to))
        out.push(exerciseSample(r.metadata?.id ?? `exercise:${r.startTime}`, exerciseKind(names[r.exerciseType]), new Date(r.startTime), new Date(r.endTime), app(r.metadata?.dataOrigin))); // prettier-ignore
    }
    return out.filter(present);
  },
};
