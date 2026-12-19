/** Daily records (INC-05): wording, and form fields -> the request the server validates. Unknown stays unknown. */
import type { DailyRecord, DailyRecordIn, Progress } from '@humantwin/api-client';

import { localDate, localIso, localTime, parseLocal } from './meals';

export type RecordKind = DailyRecordIn['record_type'];

export const KINDS: { value: RecordKind; label: string }[] = [
  { value: 'weight', label: 'Weight' },
  { value: 'sleep', label: 'Sleep' },
  { value: 'exercise', label: 'Exercise' },
  { value: 'steps', label: 'Steps' },
  { value: 'activity', label: 'Activity level' },
  { value: 'stress', label: 'Stress' },
  { value: 'energy', label: 'Energy' },
  { value: 'symptom', label: 'Symptom' },
  { value: 'routine', label: 'Routine' },
];

type Level = Extract<DailyRecordIn, { record_type: 'activity' }>['level'];
export const LEVELS: { value: Level; label: string }[] = [
  { value: 'inactive', label: 'Inactive' },
  { value: 'low_active', label: 'Low active' },
  { value: 'active', label: 'Active' },
  { value: 'very_active', label: 'Very active' },
];
export const levelLabel = (v: string | null | undefined) => LEVELS.find((l) => l.value === v)?.label ?? 'Unknown';

/** 450 -> "7 h 30 min" */
export function formatMinutes(total: number): string {
  const all = Math.round(total);
  const [h, m] = [Math.floor(all / 60), all % 60];
  if (!h) return `${m} min`;
  return m ? `${h} h ${m} min` : `${h} h`;
}

const number = (n: number) => n.toLocaleString('en-US', { maximumFractionDigits: 1 });

export function recordTitle(r: Pick<DailyRecord, 'record_type' | 'label'>): string {
  if (['exercise', 'symptom', 'routine'].includes(r.record_type) && r.label) return r.label;
  return KINDS.find((k) => k.value === r.record_type)?.label ?? r.record_type;
}

/** "5 km in 1 h", "5 km, time unknown", "30 min" */
function amountOf(km: number | null | undefined, minutes: number | null | undefined): string {
  if (!km) return minutes ? formatMinutes(minutes) : 'Unknown';
  return minutes ? `${number(km)} km in ${formatMinutes(minutes)}` : `${number(km)} km, time unknown`;
}

const clock = (iso: string) => localTime(new Date(iso));

export function recordValue(r: DailyRecord): string {
  const v = r.value;
  switch (r.record_type) {
    case 'activity':
      return levelLabel(r.label);
    case 'steps':
      return `${number(v ?? 0)} steps`;
    case 'exercise':
      return amountOf(r.distance_km, v);
    case 'sleep':
      return r.end_time
        ? `${formatMinutes(v ?? 0)} · ${clock(r.event_time)} to ${clock(r.end_time)}`
        : formatMinutes(v ?? 0);
    case 'weight':
      return `${number(v ?? 0)} kg`;
    case 'stress':
    case 'energy':
      return `${v} of 10`;
    case 'symptom':
      return v === null ? 'Severity unknown' : `${v} of 10`;
    default:
      return 'Recorded';
  }
}

/** The energy line under an exercise: always called an estimate, or why there is none. */
export function estimateLine(r: DailyRecord): string | null {
  if (!r.estimate) return null;
  return r.estimate.kcal === null ? r.estimate.method : `About ${number(r.estimate.kcal)} kcal (estimate)`;
}

/** What quick add understood, in full, so the user can check it before saving. */
export function describeProposal(p: DailyRecordIn, exerciseLabel: (key: string) => string): string {
  const dayOf = (iso: string) => `on ${iso.slice(0, 10)}`;
  switch (p.record_type) {
    case 'weight':
      return `Weight: ${number(Number(p.weight_kg))} kg, ${dayOf(p.at)}`;
    case 'steps':
      return `Steps: ${number(p.steps)} in total ${dayOf(p.at)}`;
    case 'activity':
      return `Activity level: ${levelLabel(p.level)}, ${dayOf(p.at)}`;
    case 'exercise':
      return `${p.name ?? exerciseLabel(p.exercise)}: ${amountOf(p.distance_km ? Number(p.distance_km) : null, p.minutes)}, ${dayOf(p.at)}`;
    case 'sleep':
      return p.start && p.end
        ? `Sleep: ${p.start.slice(11, 16)} to ${p.end.slice(11, 16)}, waking up ${dayOf(p.end)}`
        : `Sleep: ${formatMinutes(p.minutes ?? 0)}, waking up ${dayOf(p.at ?? '')}`;
    case 'stress':
      return `Stress: ${p.score} of 10, ${dayOf(p.at)}`;
    case 'energy':
      return `Energy: ${p.score} of 10, ${dayOf(p.at)}`;
    default:
      return `${p.name}, ${dayOf(p.at)}`;
  }
}

// ---- Form ----

export type RecordDraft = {
  kind: RecordKind;
  date: string;
  time: string; // sleep: the wake-up time
  asleep: string; // sleep: the time of falling asleep
  onlyDuration: boolean;
  distance: string; // km, exercise only
  value: string; // kg, steps, minutes, hours of sleep
  score: string | null;
  level: Level | null;
  exercise: string | null;
  name: string;
};

export function emptyDraft(kind: RecordKind, now: Date): RecordDraft {
  return {
    kind,
    date: localDate(now),
    time: kind === 'sleep' ? '' : localTime(now),
    asleep: '',
    onlyDuration: false,
    distance: '',
    value: '',
    score: null,
    level: null,
    exercise: null,
    name: '',
  };
}

export function draftFromRecord(r: DailyRecord): RecordDraft {
  const at = new Date(r.event_time);
  const end = r.end_time ? new Date(r.end_time) : null;
  const sleep = r.record_type === 'sleep';
  return {
    ...emptyDraft(r.record_type as RecordKind, at),
    time: localTime(sleep && end ? end : at),
    date: r.local_date,
    asleep: sleep && end ? localTime(at) : '',
    onlyDuration: sleep && !end,
    value: r.value === null ? '' : String(sleep ? Math.round((r.value / 60) * 100) / 100 : r.value),
    distance: r.distance_km ? String(r.distance_km) : '',
    score: r.unit?.startsWith('0-10') && r.value !== null ? String(r.value) : null,
    level: r.record_type === 'activity' ? (r.label as Level) : null,
    exercise: r.exercise,
    name: r.label ?? '',
  };
}

const toNumber = (t: string) => (t.trim() ? Number(t.trim().replace(',', '.')) : NaN);
type Result = { body: DailyRecordIn; error: null } | { body: null; error: string };
const fail = (error: string): Result => ({ body: null, error });
const done = (body: DailyRecordIn): Result => ({ body, error: null });

/** `timeKnown` false keeps an exercise added without a start time from looking like a timed one. */
export function draftToBody(d: RecordDraft, now: Date, timeKnown = true): Result {
  const n = toNumber(d.value);
  const day = parseLocal(d.date, '00:00');
  if (!day) return fail('Enter the date as YYYY-MM-DD.');

  if (d.kind === 'sleep') {
    if (d.onlyDuration) {
      if (!(n > 0 && n <= 24)) return fail('Enter how many hours you slept, for example 6.5.');
      const at = d.date === localDate(now) ? now : parseLocal(d.date, '12:00')!;
      if (at > now) return fail('This day is in the future.');
      return done({ record_type: 'sleep', minutes: Math.round(n * 60), at: localIso(at) });
    }
    const end = parseLocal(d.date, d.time);
    let start = parseLocal(d.date, d.asleep);
    if (!end || !start) return fail('Enter both times as HH:MM, for example 23:00 and 07:00.');
    if (start >= end) start = new Date(start.getFullYear(), start.getMonth(), start.getDate() - 1, start.getHours(), start.getMinutes()); // prettier-ignore
    if (end > now) return fail('The wake-up time is in the future.');
    return done({ record_type: 'sleep', start: localIso(start), end: localIso(end) });
  }

  const when = parseLocal(d.date, d.time);
  if (!when) return fail('Enter the time as HH:MM.');
  if (when > now) return fail('This time is in the future.');
  const at = localIso(when);
  const score = d.score === null ? null : Number(d.score);
  switch (d.kind) {
    case 'weight':
      if (!(n >= 20 && n <= 400)) return fail('Weight in kg, between 20 and 400.');
      return done({ record_type: 'weight', weight_kg: Math.round(n * 10) / 10, at });
    case 'steps':
      if (!(Number.isInteger(n) && n >= 0 && n <= 200000)) return fail('Enter the day’s steps as a whole number.');
      return done({ record_type: 'steps', steps: n, at });
    case 'exercise':
      if (!d.exercise) return fail('Choose the exercise.');
      if (d.exercise === 'other' && !d.name.trim()) return fail('Give the exercise a name.');
      const km = toNumber(d.distance);
      if (!d.value.trim() && !d.distance.trim()) return fail('Enter how long or how far.');
      if (d.value.trim() && !(Number.isInteger(n) && n >= 1 && n <= 1440))
        return fail('Enter the minutes as a whole number.');
      if (d.distance.trim() && !(km > 0 && km <= 500)) return fail('Distance in km, up to 500.');
      return done({
        record_type: 'exercise',
        exercise: d.exercise,
        name: d.exercise === 'other' ? d.name.trim() : null,
        minutes: d.value.trim() ? n : null,
        distance_km: d.distance.trim() ? Math.round(km * 1000) / 1000 : null,
        at,
        time_known: timeKnown,
      });
    case 'activity':
      return d.level ? done({ record_type: 'activity', level: d.level, at }) : fail('Choose how active the day was.');
    case 'stress':
    case 'energy':
      return score === null ? fail('Choose a number from 0 to 10.') : done({ record_type: d.kind, score, at });
    case 'symptom':
      return d.name.trim()
        ? done({ record_type: 'symptom', name: d.name.trim(), severity: score, at })
        : fail('Name the symptom.');
    case 'routine':
      return d.name.trim() ? done({ record_type: 'routine', name: d.name.trim(), at }) : fail('Name the routine.');
  }
}

// ---- Progress ----

/** "Reference: up to 2,300 mg a day". Only called for a target the server sent, which always has a source. */
export function describeTarget(t: Progress['targets'][number]): string {
  if (t.key === 'weight_kg') return `${number(t.lower ?? 0)} kg`;
  const unit = `${t.unit.replace(/\/day$/, '')} a day`; // the reference table writes "mg/day"
  if (t.lower !== null && t.upper !== null) {
    return t.lower === t.upper ? `about ${number(t.lower)} ${unit}` : `${number(t.lower)}–${number(t.upper)} ${unit}`;
  }
  if (t.upper !== null) return `up to ${number(t.upper)} ${unit}`;
  return t.lower !== null ? `at least ${number(t.lower)} ${unit}` : '';
}

export function describeAverage(a: Progress['averages'][number]): string {
  if (a.average === null) return 'unknown';
  const value = a.unit === 'min' ? formatMinutes(a.average) : `${number(Math.round(a.average))} ${a.unit}`;
  return `${value} a day, over ${a.days_counted} ${a.days_counted === 1 ? 'day' : 'days'}`;
}
