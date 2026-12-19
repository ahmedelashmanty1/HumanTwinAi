/** Wording and small rules for the Suggest screen. The server decides everything; this only presents it. */
import type { Recommendation, RecommendationCheck } from '@humantwin/api-client';

export type CheckResult = RecommendationCheck['result'];

export const CHECK_LABEL: Record<RecommendationCheck['check_type'], string> = {
  foods_known: 'Foods known',
  allergies: 'Allergies',
  medicines: 'Medicines',
  clinical_limits: 'Nutrition limits',
  twin_version: 'Twin version',
};

export const RESULT_LABEL: Record<CheckResult, string> = {
  PASSED: 'Passed',
  FAILED: 'Failed',
  UNRESOLVED: 'Unresolved',
  NOT_APPLICABLE: 'Not applicable',
  ERROR: 'Could not run',
};

export function resultTone(result: CheckResult): 'ok' | 'warn' | 'neutral' {
  if (result === 'PASSED') return 'ok';
  return result === 'NOT_APPLICABLE' ? 'neutral' : 'warn';
}

export const isWorking = (r: Pick<Recommendation, 'status'> | null | undefined) =>
  r?.status === 'REQUESTED' || r?.status === 'CANDIDATE';

export const STATE_TITLE: Record<'WITHHELD' | 'NEEDS_INFORMATION' | 'INCOMPLETE' | 'OUTDATED', string> = {
  WITHHELD: 'No meal to suggest',
  NEEDS_INFORMATION: 'Some information is missing',
  INCOMPLETE: 'The check did not finish',
  OUTDATED: 'This suggestion is outdated',
};

/** Where the missing information is entered. */
export const FIX = {
  about: { label: 'Complete “About you”', href: '/profile/about' },
  allergies: { label: 'Add your allergies', href: '/profile/allergies' },
  medications: { label: 'Open your medicines', href: '/medications' },
  preferences: { label: 'Edit your dietary rules', href: '/profile/preferences' },
} as const;

export const OUTCOME_LABEL: Record<Recommendation['considered'][number]['outcome'], string> = {
  BLOCKED: 'Blocked',
  NOT_CLEARED: 'Not cleared',
  RULE_EXCLUDED: 'Against your rules',
  REJECTED: 'Rejected by a dietitian',
  RANKED_OUT: 'You dislike it',
};

const NUTRIENT: Record<string, string> = {
  carbohydrate: 'Carbohydrate',
  fat: 'Fat',
  protein: 'Protein',
  fibre: 'Fibre',
  energy: 'Energy',
};

/** One reference line. A single meal is only "part of a day" for daily amounts, never "too low". */
export function describeReference(r: Recommendation['references'][number]): string {
  const name = NUTRIENT[r.nutrient] ?? r.nutrient;
  if (r.kind === 'EER') {
    const need = r.lower === r.upper ? `${r.lower}` : `${r.lower}–${r.upper}`;
    return `${name}: ${r.value} kcal of an estimated ${need} kcal daily need`;
  }
  if (r.status === 'part_of_day') return `${name}: ${r.value} g of the ${r.lower} g daily reference`;
  return `${name}: ${r.value}% of this meal’s energy, ${r.status} the ${r.lower}–${r.upper}% range`;
}
