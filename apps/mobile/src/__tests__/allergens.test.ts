import { describe, expect, it } from '@jest/globals';
import type { AllergenGroup } from '@humantwin/api-client';

import { classifyAllergy, normalizeName } from '@/lib/allergens';

const groups: AllergenGroup[] = [
  { id: 'sesame', name: 'Sesame', aliases: ['sesame', 'sesame allergy', 'سمسم'] },
  { id: 'peanut', name: 'Peanut', aliases: ['peanut', 'peanuts'] },
];

describe('allergy preview', () => {
  it('normalises like the knowledge graph', () => {
    expect(normalizeName('  Sesame   Allergy ')).toBe('sesame allergy');
    expect(normalizeName('سَمسم')).toBe('سمسم'); // diacritics removed
    expect(normalizeName('tree_nuts')).toBe('tree nuts');
  });

  it('maps known names to their group and leaves others unsupported', () => {
    expect(classifyAllergy('PEANUTS', groups).group?.id).toBe('peanut');
    expect(classifyAllergy('سمسم', groups).group?.name).toBe('Sesame');
    expect(classifyAllergy('kiwi', groups).group).toBeNull();
  });
});
