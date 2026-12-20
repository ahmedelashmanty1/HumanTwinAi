/**
 * Live preview of how an allergy will be classified, using the knowledge graph's alias list from the API.
 * The same normalisation as the KG (NFKC, case-folded, Arabic diacritics and tatweel removed, spaces collapsed).
 * The server decides when saving; this only tells the user early.
 */
import type { AllergenGroup } from '@humantwin/api-client';

export function normalizeName(value: string): string {
  return value
    .normalize('NFKC')
    .toLowerCase()
    .replace(/_/g, ' ')
    .replace(/[ً-ٰٟـ]/g, '')
    .split(/\s+/)
    .filter(Boolean)
    .join(' ');
}

export type AllergyPreview = { name: string; group: AllergenGroup | null };

export function classifyAllergy(name: string, groups: AllergenGroup[]): AllergyPreview {
  const key = normalizeName(name);
  const group = groups.find((g) => g.aliases.includes(key)) ?? null;
  return { name, group };
}

/** A group whose name contains what was typed ("shellfish", "nuts"): offered as a question, never applied. */
export function nearGroup(name: string, groups: AllergenGroup[]): AllergenGroup | null {
  const key = normalizeName(name);
  if (key.length < 3) return null;
  return groups.find((g) => normalizeName(g.name).split(' ').includes(key)) ?? null;
}
