import { useRouter } from 'expo-router';
import { useState } from 'react';

import { Button, SavedNote } from '@/components/form';
import { MealForm } from '@/components/meal';
import { Page } from '@/components/ui';
import { allergyQuestion } from '@/lib/photo';
import { useAddMeal, useIdempotencyKey } from '@/lib/queries';

export default function AddMealScreen() {
  const router = useRouter();
  const add = useAddMeal();
  const idem = useIdempotencyKey(); // the same key for retries of this form (CI02)
  const [saved, setSaved] = useState<{ id: string; version: number | null } | null>(null);

  if (saved) {
    return (
      <Page>
        <SavedNote version={saved.version} />
        <Button
          testID="open-meal"
          title="See the meal"
          onPress={() => router.replace({ pathname: '/meals/[id]', params: { id: saved.id } })}
        />
        <Button title="Back to the log" kind="secondary" onPress={() => router.back()} />
      </Page>
    );
  }

  return (
    <Page intro="Enter what you ate by hand. Nutrients come from USDA FoodData Central; unknown values stay unknown.">
      <MealForm
        submitLabel="Confirm meal"
        busy={add.isPending}
        error={allergyQuestion(add.error) ? undefined : add.error?.message}
        question={allergyQuestion(add.error)}
        onSubmit={async (body) => {
          const r = await add.mutateAsync({ body, key: idem.key }).catch(() => null);
          if (r) setSaved({ id: r.meal.meal_id, version: r.twin_version });
        }}
      />
    </Page>
  );
}
