import { describe, expect, it } from '@jest/globals';
import type { Candidate, FoodOption } from '@humantwin/api-client';

import { allergyQuestion, chooseOption, confirmBody, gramsLabel, reviewFromCandidates, setAccepted } from '@/lib/photo';

const rice = {
  food_id: 'f-rice',
  fdc_id: '168878',
  name: 'Rice, white, cooked',
  match: 'alias',
  energy_kcal_per_100g: 130,
};
const tahini = {
  food_id: 'f-tahini',
  fdc_id: '168604',
  name: 'Seeds, sesame butter, tahini',
  match: 'name',
  energy_kcal_per_100g: 595,
};
const similar = {
  food_id: 'f-bread',
  fdc_id: '172683',
  name: 'Bread, pita, white',
  match: 'similar',
  energy_kcal_per_100g: 275,
} as FoodOption;

const candidates = [
  {
    index: 0,
    status: 'predicted',
    predicted_name: 'rice',
    estimate_grams: 150,
    food: rice,
    match: 'alias',
    options: [rice],
    kg: null,
    contains: [],
    allergy_flags: [],
  },
  {
    index: 1,
    status: 'predicted',
    predicted_name: 'tahini',
    estimate_grams: 20,
    food: tahini,
    match: 'name',
    options: [tahini],
    kg: null,
    contains: [],
    allergy_flags: [{ allergen_id: 'g-sesame', allergen: 'sesame', via: 'tahini' }],
  },
  {
    index: 2,
    status: 'predicted',
    predicted_name: 'baladi bread',
    estimate_grams: null,
    food: null,
    match: 'similar',
    options: [similar],
    kg: null,
    contains: [],
    allergy_flags: [],
  },
] as unknown as Candidate[];

describe('photo review', () => {
  it('keeps matched predictions and holds back unmatched ones until the user picks a food', () => {
    const r = reviewFromCandidates(candidates);
    expect(r.map((x) => x.accepted)).toEqual([true, true, false]);
    expect(r[2].draft).toBeNull();
    expect(setAccepted(r[2], true).accepted).toBe(false); // nothing to keep yet
    const picked = chooseOption(r[2], similar);
    expect(picked.accepted).toBe(true);
    expect(picked.draft?.grams).toBe(100);
    expect(gramsLabel(picked)).toBe('no estimate: set the grams');
  });

  it('labels the model grams as an estimate until the user changes them', () => {
    const r = reviewFromCandidates(candidates)[0];
    expect(gramsLabel(r)).toBe('estimate from the photo: check it');
    expect(gramsLabel({ ...r, draft: { ...r.draft!, grams: 180 } })).toBeNull();
  });

  it('turns only the allergy refusal into a question', () => {
    const refusal = Object.assign(new Error('Not checked for wheat: spaghetti.'), {
      code: 'allergy_confirmation_needed',
    });
    expect(allergyQuestion(refusal)).toBe('Not checked for wheat: spaghetti.');
    expect(allergyQuestion(Object.assign(new Error('x'), { code: 'not_a_draft' }))).toBeNull();
    expect(allergyQuestion(null)).toBeNull();
  });

  it('sends every decision and only the kept foods', () => {
    const r = reviewFromCandidates(candidates);
    const body = confirmBody([r[0], setAccepted(r[1], false), r[2]], [], '2026-12-18T13:00:00+02:00', 'lunch', false);
    expect(body.items).toEqual([{ food_id: 'f-rice', grams: 150, candidate_index: 0 }]);
    expect(body.decisions).toEqual([
      { index: 0, decision: 'accepted' },
      { index: 1, decision: 'rejected' },
      { index: 2, decision: 'rejected' },
    ]);
    expect(body.allergy_confirmed).toBe(false);
  });
});
