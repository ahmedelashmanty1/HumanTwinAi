import { describe, expect, it, jest } from '@jest/globals';
import type { DeclaredList, MedicationLookup, TwinVersion } from '@humantwin/api-client';
import { fireEvent, render, screen } from '@testing-library/react-native';

// jest.mock calls below are hoisted above these imports by babel-jest.
import { MedicationForm } from '@/components/medication';
import { DeclaredEditor } from '@/components/profile';
import { describeChange, VersionCard } from '@/components/twin';

const mockPush = jest.fn();
jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock('expo-web-browser', () => ({ openBrowserAsync: jest.fn() }));

const mockLookupResult: MedicationLookup = {
  name: 'metformin',
  route: 'oral',
  matching_status: 'NEEDS_PRODUCT',
  interaction_check: 'UNRESOLVED',
  drug: { drug_id: 'DDID:D00230', name: 'Metformin' },
  candidates: [],
  products: [
    {
      set_id: 'set-1',
      title: 'Metformin Hydrochloride',
      formulation: 'oral-tablet',
      manufacturer: ['Maker A'],
      label_date: '2024-08-21',
      source_url: 'https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=set-1',
    },
  ],
  message: 'Choose the exact product from the list. Until then, checks for this medicine stay unresolved (rule R6).',
};
const mockLookup = jest.fn(async (_name: string, _route?: string) => mockLookupResult);

jest.mock('@/lib/queries', () => ({
  useAllergenGroups: () => ({
    data: [
      { id: 'sesame', name: 'Sesame', aliases: ['sesame'] },
      { id: 'peanut', name: 'Peanut', aliases: ['peanut', 'peanuts'] },
    ],
  }),
  lookupMedication: (name: string, route?: string) => mockLookup(name, route),
}));

describe('DeclaredEditor (allergies)', () => {
  it('keeps "not answered" apart from "none"', async () => {
    const onChange = jest.fn<(v: DeclaredList) => void>();
    await render(<DeclaredEditor kind="allergies" value={{ declared: 'unknown', items: [] }} onChange={onChange} />);
    expect(screen.getByText(/Meals cannot pass the allergy check until you answer/)).toBeTruthy();
    await fireEvent.press(screen.getByText('No known allergies'));
    expect(onChange).toHaveBeenLastCalledWith({ declared: 'none', items: [] });
  });

  it('shows which allergies can be checked', async () => {
    await render(
      <DeclaredEditor
        kind="allergies"
        value={{ declared: 'listed', items: ['peanuts', 'kiwi'] }}
        onChange={() => {}}
      />,
    );
    expect(screen.getByText('Checked as: Peanut')).toBeTruthy();
    expect(screen.getByText(/Cannot be checked/)).toBeTruthy();
  });
});

describe('MedicationForm', () => {
  it('looks up the medicine, offers its products and sends the chosen one', async () => {
    const onSubmit = jest.fn();
    await render(<MedicationForm submitLabel="Save medicine" busy={false} onSubmit={onSubmit} />);
    await fireEvent.changeText(screen.getByTestId('med-name'), 'metformin');
    await fireEvent.press(screen.getByTestId('med-find'));
    expect(mockLookup).toHaveBeenCalledWith('metformin', 'oral');
    expect(await screen.findByText('Unresolved: choose the exact product')).toBeTruthy();
    expect(screen.getByText('Without the exact product, checks for this medicine stay unresolved.')).toBeTruthy();
    await fireEvent.press(screen.getByTestId('product-set-1'));
    await fireEvent.press(screen.getByTestId('med-save'));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'metformin', route: 'oral', product_set_id: 'set-1', schedule: null }),
    );
  });
});

describe('Twin history', () => {
  const version: TwinVersion = {
    version: 2,
    created_at: '2026-12-17T10:00:00Z',
    reason: 'Medication added',
    changes: [
      { section: 'medications', change: 'added', label: 'metformin', before: null, after: { name: 'metformin' } },
      { section: 'person', change: 'changed', label: 'Weight (kg)', before: '70', after: '69.5' },
    ],
    sources: [{ record_type: 'medication', record_id: 'med-1' }],
  };

  it('describes what changed', () => {
    expect(describeChange(version.changes[0])).toBe('+ metformin');
    expect(describeChange({ section: 'goals', change: 'added', label: 'weight_loss' })).toBe('+ Lose weight');
    expect(describeChange(version.changes[1])).toBe('Weight (kg): 70 → 69.5');
    expect(describeChange({ section: 'person', change: 'changed', label: 'Sex', before: null, after: 'female' })).toBe(
      'Sex: unknown → female',
    );
  });

  it('links each version to the records behind it', async () => {
    await render(<VersionCard version={version} current />);
    expect(screen.getByText('Version 2')).toBeTruthy();
    expect(screen.getByText('current')).toBeTruthy();
    await fireEvent.press(screen.getByText('Medicine →'));
    expect(mockPush).toHaveBeenCalledWith({ pathname: '/medications/[id]', params: { id: 'med-1' } });
  });
});
