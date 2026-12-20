import { expect, it, jest } from '@jest/globals';
import { fireEvent, render, screen } from '@testing-library/react-native';

import AddMealScreen from '@/app/meals/add';
import { Conflicts } from '@/components/profile';
import type { Profile } from '@humantwin/api-client';

const mockSave = jest.fn<(x: { body: object; key: string }) => Promise<unknown>>();
const mockBody = { items: [{ food_id: 'f', grams: 100 }], meal_time: '2026-12-19T13:00:00+02:00', meal_type: 'lunch' };

jest.mock('expo-router', () => ({ useRouter: () => ({ back: jest.fn(), replace: jest.fn() }) }));
jest.mock('@/lib/queries', () => ({
  useAddMeal: () => ({ mutateAsync: mockSave, isPending: false, error: null }),
  useIdempotencyKey: () => ({ key: 'k', renew: jest.fn() }),
}));
jest.mock('@/components/meal', () => {
  const { Button } = jest.requireActual<typeof import('@/components/form')>('@/components/form');
  return {
    MealForm: ({ onSubmit }: { onSubmit: (b: object) => void }) => (
      <Button testID="save-meal" title="Save" onPress={() => onSubmit(mockBody)} />
    ),
  };
});

it('asks before saving the same meal twice, and saves it only when the user says it is another', async () => {
  mockSave.mockRejectedValueOnce(Object.assign(new Error('Is this another?'), { code: 'duplicate_meal' }));
  mockSave.mockResolvedValueOnce({ twin_version: 4, meal: { meal_id: 'm' } });
  await render(<AddMealScreen />);
  await fireEvent.press(screen.getByTestId('save-meal'));
  expect((await screen.findByTestId('duplicate')).props.children).toBe('Is this another?');
  await fireEvent.press(screen.getByTestId('duplicate-yes'));
  expect(mockSave.mock.calls[1][0]).toEqual({ body: { ...mockBody, confirm_new: true }, key: 'k' });
  expect(await screen.findByTestId('open-meal')).toBeTruthy();
});

it('shows a liked food that is also an allergen', async () => {
  await render(
    <Conflicts profile={{ conflicts: [{ food: 'shrimp', allergen: 'shellfish' }] } as unknown as Profile} />,
  );
  expect(screen.getByTestId('conflict')).toBeTruthy();
  expect(screen.getByText(/Until then the allergy applies/)).toBeTruthy();
});
