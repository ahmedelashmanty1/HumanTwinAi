import { describe, expect, it } from '@jest/globals';

import {
  describeNutrient,
  guessMealType,
  itemGrams,
  itemToBody,
  localIso,
  parseLocal,
  stepItem,
  validItems,
  type DraftItem,
} from '@/lib/meals';

const rice: DraftItem = { food_id: 'f1', name: 'Rice', fdc_id: '169757', grams: 150 };
const cup = { portion_id: 'p1', label: '1 cup', gram_weight: 158, quantity: 1 };

describe('meal helpers', () => {
  it('never shows an unknown nutrient as zero', () => {
    expect(describeNutrient({ value: null, unit: 'kcal', complete: false })).toBe('unknown');
    expect(describeNutrient({ value: 0, unit: 'g', complete: true })).toBe('0.0 g');
    expect(describeNutrient({ value: 195, unit: 'kcal', complete: false })).toBe('at least 195 kcal');
    expect(describeNutrient({ value: 1450.4, unit: 'kcal', complete: true })).toBe('1,450 kcal');
    expect(describeNutrient({ value: 12.34, unit: 'g', complete: true })).toBe('12.3 g');
  });

  it('sends grams, or a portion with its quantity', () => {
    expect(itemToBody(rice)).toEqual({ food_id: 'f1', grams: 150 });
    const withCup = { ...rice, portion: cup };
    expect(itemToBody(withCup)).toEqual({ food_id: 'f1', portion_id: 'p1', quantity: 1 });
    expect(itemGrams(withCup)).toBe(158);
    expect(itemGrams(stepItem(withCup, 1))).toBe(237); // 1.5 cups
  });

  it('steps grams by 10 within limits', () => {
    expect(stepItem(rice, 1).grams).toBe(160);
    expect(stepItem({ ...rice, grams: 10 }, -1).grams).toBe(10);
    expect(stepItem({ ...rice, grams: 5000 }, 1).grams).toBe(5000);
    expect(stepItem({ ...rice, portion: { ...cup, quantity: 0.5 } }, -1).portion?.quantity).toBe(0.5);
  });

  it('accepts only real amounts', () => {
    expect(validItems([])).toBe(false);
    expect(validItems([rice])).toBe(true);
    expect(validItems([{ ...rice, grams: 0 }])).toBe(false);
    expect(validItems([{ ...rice, grams: 6000 }])).toBe(false);
    expect(validItems([{ ...rice, grams: NaN }])).toBe(false);
  });

  it('keeps the phone time zone so the meal stays on the user’s own day', () => {
    const d = parseLocal('2026-12-17', '23:30');
    expect(d).not.toBeNull();
    const iso = localIso(d!);
    expect(iso.startsWith('2026-12-17T23:30:00')).toBe(true);
    expect(iso).toMatch(/[+-]\d{2}:\d{2}$/);
    expect(parseLocal('2026-02-30', '12:00')).toBeNull();
    expect(parseLocal('2026-12-17', '25:00')).toBeNull();
    expect(parseLocal('17/12/2026', '12:00')).toBeNull();
  });

  it('suggests a meal type from the hour', () => {
    expect([7, 13, 20, 2].map(guessMealType)).toEqual(['breakfast', 'lunch', 'dinner', 'snack']);
  });
});
