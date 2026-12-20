/** Phone health data -> the records the server accepts. Pure functions, the same for both phones. */
import type { Sample } from './types';

import { localDate, localIso } from '../meals';

const MINUTE = 60_000;
const inRange = (n: number, lo: number, hi: number) => Number.isFinite(n) && n >= lo && n <= hi;

/** One total a day. Zero is left out: the phone gives 0 both for "no steps" and for "nothing recorded". */
export function stepsSample(day: Date, count: number, origin: string | null, now: Date): Sample | null {
  const steps = Math.round(count);
  if (!inRange(steps, 1, 200_000)) return null;
  const end = new Date(day.getFullYear(), day.getMonth(), day.getDate(), 23, 59);
  const at = localIso(end > now ? now : end);
  return { external_id: `steps:${localDate(day)}`, origin, record: { record_type: 'steps', steps, at } };
}

export function weightSample(id: string, at: Date, kg: number, origin: string | null): Sample | null {
  if (!inRange(kg, 20, 400)) return null;
  const weight_kg = Math.round(kg * 10) / 10;
  return { external_id: id, origin, record: { record_type: 'weight', weight_kg, at: localIso(at) } };
}

export function sleepSample(id: string, start: Date, end: Date, origin: string | null): Sample | null {
  if (!inRange((end.getTime() - start.getTime()) / MINUTE, 1, 24 * 60)) return null;
  return { external_id: id, origin, record: { record_type: 'sleep', start: localIso(start), end: localIso(end) } };
}

export function exerciseSample(
  id: string,
  kind: { exercise: string; name: string | null },
  start: Date,
  end: Date,
  origin: string | null,
): Sample | null {
  const minutes = Math.round((end.getTime() - start.getTime()) / MINUTE);
  if (!inRange(minutes, 1, 24 * 60)) return null;
  const record = { record_type: 'exercise' as const, ...kind, minutes, at: localIso(start), time_known: true };
  return { external_id: id, origin, record };
}

export type Stretch = { start: Date; end: Date; origin: string | null };

/**
 * Apple Health stores a night as many short stages, often from a watch and a phone at once. Stages less than an hour
 * apart are one sleep, from the first to the last; overlapping ones are not added up.
 */
export function joinSleep(stages: Stretch[]): Stretch[] {
  const out: Stretch[] = [];
  for (const s of [...stages].sort((a, b) => a.start.getTime() - b.start.getTime())) {
    const last = out[out.length - 1];
    if (last && s.start.getTime() - last.end.getTime() <= 60 * MINUTE) {
      if (s.end > last.end) last.end = s.end;
    } else out.push({ ...s });
  }
  return out;
}

/** "RUNNING_TREADMILL", "traditionalStrengthTraining" -> our exercise, or "other" with a readable name. */
const KNOWN: Record<string, string> = {
  walking: 'walking',
  running: 'running',
  'running treadmill': 'running',
  biking: 'cycling',
  cycling: 'cycling',
  swimming: 'swimming',
  'swimming pool': 'swimming',
  'swimming open water': 'swimming',
  yoga: 'yoga',
  soccer: 'football',
  basketball: 'basketball',
  tennis: 'tennis',
  'strength training': 'weights',
  weightlifting: 'weights',
  'traditional strength training': 'weights',
};
export function exerciseKind(phoneName: string | undefined): { exercise: string; name: string | null } {
  const words = (phoneName ?? 'other workout')
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/_/g, ' ')
    .toLowerCase();
  if (KNOWN[words]) return { exercise: KNOWN[words], name: null };
  return { exercise: 'other', name: words === 'other' ? 'Workout' : words[0].toUpperCase() + words.slice(1) };
}

/** The start of each local day from `from` to `to`, oldest first. */
export function daysBetween(from: Date, to: Date): Date[] {
  const out: Date[] = [];
  for (let d = new Date(from.getFullYear(), from.getMonth(), from.getDate()); d <= to;) {
    out.push(d);
    d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1);
  }
  return out;
}

export const present = (s: Sample | null): s is Sample => s !== null;
