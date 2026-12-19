import { describe, expect, it } from '@jest/globals';
import type { AllergenGroup } from '@humantwin/api-client';

import { classifyAllergy, nearGroup, normalizeName } from '@/lib/allergens';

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

  it('offers a group for a name that is only part of it, and never applies it', () => {
    const shell = { id: 'crustacean', name: 'Crustacean shellfish', aliases: ['crustacean', 'crustacean shellfish'] };
    expect(classifyAllergy('shellfish', [...groups, shell]).group).toBeNull();
    expect(nearGroup('Shellfish', [...groups, shell])?.id).toBe('crustacean');
    expect(nearGroup('kiwi', [...groups, shell])).toBeNull();
  });
});
