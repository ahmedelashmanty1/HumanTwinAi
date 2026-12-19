/** iPhone: Apple Health (steps, sleep, workouts, weight; read only). Apple Watch data is already in it. */
import { isRunningInExpoGo } from 'expo';

import {
  daysBetween,
  exerciseKind,
  exerciseSample,
  joinSleep,
  present,
  sleepSample,
  stepsSample,
  weightSample,
} from './convert';
import type { HealthSource, Sample } from './types';

type Lib = typeof import('@kingstinct/react-native-healthkit');
/** Loaded only when used: the native part does not exist in Expo Go, where loading it would stop the app. */
// eslint-disable-next-line @typescript-eslint/no-require-imports
const lib = (): Lib => require('@kingstinct/react-native-healthkit');

const READ = [
  'HKQuantityTypeIdentifierStepCount',
  'HKCategoryTypeIdentifierSleepAnalysis',
  'HKWorkoutTypeIdentifier',
  'HKQuantityTypeIdentifierBodyMass',
] as const;
const ASLEEP = [1, 3, 4, 5]; // HKCategoryValueSleepAnalysis: every "asleep" stage, not "in bed" or "awake"

export const healthSource: HealthSource = {
  platform: 'apple_health',
  name: 'Apple Health',
  settingsHint:
    'To change what is shared, open the Health app, tap your picture, then Apps. Apple does not tell us what you refused: it only looks empty.',

  async status() {
    if (isRunningInExpoGo()) return 'unsupported';
    return (await lib().isHealthDataAvailableAsync()) ? 'ready' : 'unsupported';
  },

  connect: () => lib().requestAuthorization({ toRead: READ }),

  async read(from, to) {
    const h = lib();
    const filter = { date: { startDate: from, endDate: to } };
    const out: (Sample | null)[] = [];
    for (const day of daysBetween(from, to)) {
      const next = new Date(day.getFullYear(), day.getMonth(), day.getDate() + 1);
      // Apple's own total: steps counted by both an iPhone and a watch are not added twice
      const total = await h.queryStatisticsForQuantity('HKQuantityTypeIdentifierStepCount', ['cumulativeSum'], {
        filter: { date: { startDate: day, endDate: next > to ? to : next } },
        unit: 'count',
      });
      out.push(stepsSample(day, total.sumQuantity?.quantity ?? 0, total.sources[0]?.name ?? null, to));
    }
    for (const w of await h.queryQuantitySamples('HKQuantityTypeIdentifierBodyMass', { filter, limit: 0, unit: 'kg' }))
      out.push(weightSample(w.uuid, w.startDate, w.quantity, w.sourceRevision.source.name));
    // From a day earlier, so a night that began before the first day is seen whole and left out, never cut at midnight
    const nights = { date: { startDate: new Date(from.getTime() - 86_400_000), endDate: to } };
    const stages = await h.queryCategorySamples('HKCategoryTypeIdentifierSleepAnalysis', { filter: nights, limit: 0 });
    const asleep = stages
      .filter((s) => ASLEEP.includes(s.value))
      .map((s) => ({ start: s.startDate, end: s.endDate, origin: s.sourceRevision.source.name }));
    for (const s of joinSleep(asleep).filter((x) => x.start >= from))
      out.push(sleepSample(`sleep:${s.start.toISOString()}`, s.start, s.end, s.origin));
    for (const w of await h.queryWorkoutSamples({ filter, limit: 0 }))
      out.push(exerciseSample(w.uuid, exerciseKind(h.WorkoutActivityType[w.workoutActivityType]), w.startDate, w.endDate, w.sourceRevision.source.name)); // prettier-ignore
    return out.filter(present);
  },
};
