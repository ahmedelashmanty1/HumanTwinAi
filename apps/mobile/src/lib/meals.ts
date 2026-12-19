/** Meal-entry helpers (pure, testable): drafts, local times with the phone's offset, nutrient wording. */
import type { Meal, MealIn, Nutrient } from '@humantwin/api-client';

export type MealType = NonNullable<MealIn['meal_type']>;

export const MEAL_TYPES: { value: MealType; label: string }[] = [
  { value: 'breakfast', label: 'Breakfast' },
  { value: 'lunch', label: 'Lunch' },
  { value: 'dinner', label: 'Dinner' },
  { value: 'snack', label: 'Snack' },
];

export function mealTypeLabel(t: string | null | undefined): string {
  return MEAL_TYPES.find((m) => m.value === t)?.label ?? 'Meal';
}

/** A reasonable default for the meal type from the hour; the user can change it. */
export function guessMealType(hour: number): MealType {
  if (hour >= 5 && hour < 11) return 'breakfast';
  if (hour >= 11 && hour < 16) return 'lunch';
  if (hour >= 18 && hour < 23) return 'dinner';
  return 'snack';
}

export type DraftPortion = { portion_id: string; label: string; gram_weight: number; quantity: number };
export type DraftItem = { food_id: string; name: string; fdc_id: string; grams: number; portion?: DraftPortion };

export const GRAM_STEP = 10;
export const MAX_GRAMS = 5000;

/** Grams of an item: from the portion when one is chosen, otherwise as typed. */
export function itemGrams(item: DraftItem): number {
  return item.portion ? round1(item.portion.gram_weight * item.portion.quantity) : item.grams;
}

export function stepItem(item: DraftItem, direction: 1 | -1): DraftItem {
  if (item.portion) {
    const quantity = Math.max(0.5, Math.min(20, item.portion.quantity + 0.5 * direction));
    return { ...item, portion: { ...item.portion, quantity } };
  }
  const grams = Math.max(
    GRAM_STEP,
    Math.min(MAX_GRAMS, Math.round((item.grams + GRAM_STEP * direction) / GRAM_STEP) * GRAM_STEP),
  );
  return { ...item, grams };
}

export function itemToBody(item: DraftItem): MealIn['items'][number] {
  return item.portion
    ? { food_id: item.food_id, portion_id: item.portion.portion_id, quantity: item.portion.quantity }
    : { food_id: item.food_id, grams: item.grams };
}

export function validItems(items: DraftItem[]): boolean {
  return (
    items.length > 0 &&
    items.every((i) => Number.isFinite(itemGrams(i)) && itemGrams(i) > 0 && itemGrams(i) <= MAX_GRAMS)
  );
}

const pad = (n: number) => String(n).padStart(2, '0');

/** "2026-12-17T13:05:00+02:00": the phone's local time with its offset, so the server keeps the user's own day. */
export function localIso(d: Date): string {
  const off = -d.getTimezoneOffset();
  const sign = off >= 0 ? '+' : '-';
  const abs = Math.abs(off);
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00` +
    `${sign}${pad(Math.floor(abs / 60))}:${pad(abs % 60)}`
  );
}

export function localDate(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export function localTime(d: Date): string {
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Date + time fields -> a Date in the phone's time zone; null if either is not valid. */
export function parseLocal(date: string, time: string): Date | null {
  const dm = /^(\d{4})-(\d{2})-(\d{2})$/.exec(date.trim());
  const tm = /^(\d{1,2}):(\d{2})$/.exec(time.trim());
  if (!dm || !tm) return null;
  const [y, m, d, hh, mm] = [+dm[1], +dm[2], +dm[3], +tm[1], +tm[2]];
  if (hh > 23 || mm > 59) return null;
  const out = new Date(y, m - 1, d, hh, mm);
  return out.getFullYear() === y && out.getMonth() === m - 1 && out.getDate() === d ? out : null;
}

/** The time shown for a saved meal: the clock time as the phone entered it (from the offset in local_date). */
export function mealClock(meal: Pick<Meal, 'meal_time'>): string {
  const d = new Date(meal.meal_time);
  return Number.isNaN(d.getTime()) ? '' : localTime(d);
}

function round1(n: number): number {
  return Math.round(n * 10) / 10;
}

/** Display precision: kcal and mg as whole numbers, grams and µg with one decimal. */
export function formatAmount(value: number, unit: string): string {
  const digits = unit === 'kcal' || unit === 'mg' ? 0 : 1;
  const n = digits === 0 ? Math.round(value) : round1(value);
  return `${n.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits })} ${unit}`;
}

/**
 * How a nutrient total reads: "389 kcal"; "at least 195 kcal" when some foods have no value; "unknown" when none
 * has one. Unknown is never shown as 0.
 */
export function describeNutrient(n: Pick<Nutrient, 'value' | 'unit' | 'complete'>): string {
  if (n.value === null || n.value === undefined) return 'unknown';
  const amount = formatAmount(n.value, n.unit);
  return n.complete ? amount : `at least ${amount}`;
}

export function findNutrient<T extends { key: string }>(list: T[] | undefined, key: string): T | undefined {
  return list?.find((n) => n.key === key);
}

/** "Rice (150 g), Chicken (120 g)" for meal lists. */
export function foodsSummary(meal: Pick<Meal, 'items'>, max = 3): string {
  const names = meal.items.map((i) => `${shortName(i.name)} (${i.unit && i.unit !== 'g' ? i.unit : `${i.grams} g`})`);
  return names.length > max ? `${names.slice(0, max).join(', ')} +${names.length - max} more` : names.join(', ');
}

/** FDC names are long ("Rice, white, long-grain, regular, …"): keep the first two parts. */
export function shortName(name: string): string {
  return name.split(',').slice(0, 2).join(',').trim();
}

export function draftFromMeal(meal: Meal): DraftItem[] {
  return meal.items.map((i) => ({ food_id: i.food_id, name: i.name, fdc_id: i.fdc_id, grams: i.grams }));
}

/** The server's question when the same foods are already logged around this time, or null for any other failure. */
export function duplicateQuestion(error: unknown): string | null {
  const e = error as { code?: string; message?: string } | null;
  return e?.code === 'duplicate_meal' ? (e.message ?? 'This meal is already in your log. Is this another?') : null;
}
