/**
 * Meal-by-photo helpers (INC-03), pure and testable: turning the model's candidates into review rows the user accepts
 * or rejects, the confirm request, and which kept foods need the allergy prompt (R9).
 * Nothing here decides safety: it only keeps predictions apart from what the user confirms.
 */
import type { AllergenFlag, Candidate, FoodOption, PhotoConfirmIn } from '@humantwin/api-client';

import { itemToBody, type DraftItem, type MealType } from './meals';

export const DEFAULT_GRAMS = 100;
export const POLL_MS = 1500;

/** One predicted food under review. `draft` is null until an FDC food is chosen. */
export type ReviewItem = {
  candidateIndex: number;
  predictedName: string;
  accepted: boolean;
  draft: DraftItem | null;
  estimate: number | null; // the model's rough grams, kept only to label the starting value "estimate"
  match: Candidate['match'];
  options: FoodOption[];
  flags: AllergenFlag[];
};

function draftFrom(option: FoodOption, grams: number): DraftItem {
  return { food_id: option.food_id, name: option.name, fdc_id: option.fdc_id, grams };
}

/**
 * Candidates -> review rows. A candidate with a pre-selected food (alias or name match) starts accepted; one with only
 * "similar" options or none starts rejected until the user picks a food: unknown names are never guessed.
 */
export function reviewFromCandidates(candidates: Candidate[]): ReviewItem[] {
  return candidates.map((c) => {
    const grams = c.estimate_grams ?? DEFAULT_GRAMS;
    return {
      candidateIndex: c.index,
      predictedName: c.predicted_name,
      accepted: c.food !== null,
      draft: c.food ? draftFrom(c.food, grams) : null,
      estimate: c.estimate_grams ?? null,
      match: c.match,
      options: c.options,
      flags: c.allergy_flags,
    };
  });
}

export function chooseOption(item: ReviewItem, option: FoodOption): ReviewItem {
  const grams = item.draft?.grams ?? item.estimate ?? DEFAULT_GRAMS;
  return { ...item, draft: draftFrom(option, grams), accepted: true };
}

export function setAccepted(item: ReviewItem, accepted: boolean): ReviewItem {
  return { ...item, accepted: accepted && item.draft !== null };
}

/**
 * The allergy question the server wants answered before saving, or null for any other failure. The server decides
 * when to ask: it checks the foods the user finally chose, and asks too when a food could not be checked.
 */
export function allergyQuestion(error: unknown): string | null {
  const e = error as { code?: string; message?: string } | null;
  return e?.code === 'allergy_confirmation_needed' ? (e.message ?? 'Check these foods against your allergies.') : null;
}

/** Grams label: "estimate" only while the value is still the model's own guess. */
export function gramsLabel(item: ReviewItem): string | null {
  if (!item.draft || item.draft.portion) return null;
  if (item.estimate !== null && item.draft.grams === item.estimate) return 'estimate from the photo: check it';
  if (item.estimate === null && item.draft.grams === DEFAULT_GRAMS) return 'no estimate: set the grams';
  return null;
}

export function confirmBody(
  review: ReviewItem[],
  added: DraftItem[],
  mealTime: string,
  mealType: MealType | null,
  allergyConfirmed: boolean,
): PhotoConfirmIn {
  const kept = review.filter((r) => r.accepted && r.draft);
  return {
    meal_time: mealTime,
    meal_type: mealType,
    items: [
      ...kept.map((r) => ({ ...itemToBody(r.draft!), candidate_index: r.candidateIndex })),
      ...added.map((d) => itemToBody(d)),
    ],
    decisions: review.map((r) => ({
      index: r.candidateIndex,
      decision: r.accepted && r.draft ? ('accepted' as const) : ('rejected' as const),
    })),
    allergy_confirmed: allergyConfirmed,
    confirm_new: false,
  };
}

/** Plain words for why a photo could not be analysed; the server's message is shown with it. */
export const REASON_TITLE: Record<string, string> = {
  too_dark: 'Photo too dark',
  too_blurry: 'Photo blurred',
  too_small: 'Photo too small',
  too_large: 'Photo too large',
  not_an_image: 'Not a photo',
  empty: 'Photo missing',
  unsupported_format: 'Unsupported photo',
  timeout: 'The model took too long',
  unavailable: 'The photo model is unavailable',
  not_configured: 'Photo analysis is off',
  no_food: 'No food found',
  error: 'The model gave an error',
};
