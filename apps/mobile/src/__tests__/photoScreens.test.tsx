import { describe, expect, it, jest } from '@jest/globals';
import type { Candidate } from '@humantwin/api-client';
import { fireEvent, render, screen } from '@testing-library/react-native';
import { useState } from 'react';

import { CandidateCard } from '@/components/photo';
import { reviewFromCandidates, type ReviewItem } from '@/lib/photo';

jest.mock('expo-router', () => ({ useRouter: () => ({ push: jest.fn() }) }));
jest.mock('expo-image', () => ({ Image: () => null }));
jest.mock('@/lib/queries', () => ({
  useFoodSearch: () => ({ data: undefined, isFetching: false, error: null }),
  useFood: () => ({ data: { portions: [] } }),
}));

const tahini = {
  food_id: 'f-t',
  fdc_id: '168604',
  name: 'Seeds, sesame butter, tahini',
  match: 'name',
  energy_kcal_per_100g: 595,
};
const pita = {
  food_id: 'f-p',
  fdc_id: '172683',
  name: 'Bread, pita, white',
  match: 'similar',
  energy_kcal_per_100g: 275,
};
const mockCandidates = [
  {
    index: 0,
    status: 'predicted',
    predicted_name: 'tahini',
    estimate_grams: 20,
    food: tahini,
    match: 'name',
    options: [tahini],
    kg: null,
    contains: [],
    allergy_flags: [{ allergen_id: 'g', allergen: 'sesame', via: 'tahini' }],
  },
  {
    index: 1,
    status: 'predicted',
    predicted_name: 'baladi bread',
    estimate_grams: null,
    food: null,
    match: 'similar',
    options: [pita],
    kg: null,
    contains: ['wheat'],
    allergy_flags: [],
  },
] as unknown as Candidate[];

function Harness({ i }: { i: number }) {
  const [item, setItem] = useState<ReviewItem>(reviewFromCandidates(mockCandidates)[i]);
  return <CandidateCard item={item} onChange={setItem} />;
}

describe('photo candidate card', () => {
  it('shows a prediction with its allergy prompt and estimate label, and can be removed', async () => {
    await render(<Harness i={0} />);
    expect(screen.getByText('Predicted')).toBeTruthy();
    expect(screen.getByTestId('allergy-0')).toBeTruthy();
    expect(screen.getByText(/May contain sesame/)).toBeTruthy();
    expect(screen.getByText('estimate from the photo: check it')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('remove-0'));
    expect(screen.getByText(/will not be saved/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('keep-0'));
    expect(screen.queryByText(/will not be saved/)).toBeNull();
  });

  it('never guesses a food for a similar-only name: the user picks it', async () => {
    await render(<Harness i={1} />);
    expect(screen.getByTestId('nomatch-1')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('keep-1'));
    expect(screen.getByTestId('nomatch-1')).toBeTruthy(); // still nothing to keep
    await fireEvent.press(screen.getByText('Bread, pita, white'));
    expect(screen.getByText(/chosen by you/)).toBeTruthy();
    expect(screen.getByText('no estimate: set the grams')).toBeTruthy();
  });
});
