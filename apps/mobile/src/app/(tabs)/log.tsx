import { useRouter } from 'expo-router';
import { useMemo } from 'react';

import { Button } from '@/components/form';
import { MealCard, TotalsSummary } from '@/components/meal';
import { Card, ComingSoon, Screen, Txt } from '@/components/ui';
import { localDate } from '@/lib/meals';
import { useMeals, useNutritionDays } from '@/lib/queries';

const DAYS = 7;

function dayTitle(iso: string, today: string, yesterday: string): string {
  if (iso === today) return 'Today';
  if (iso === yesterday) return 'Yesterday';
  return new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' });
}

export default function LogScreen() {
  const router = useRouter();
  const { start, end, yesterday } = useMemo(() => {
    const now = new Date();
    const back = (n: number) => localDate(new Date(now.getFullYear(), now.getMonth(), now.getDate() - n));
    return { start: back(DAYS - 1), end: back(0), yesterday: back(1) };
  }, []);
  const meals = useMeals(start, end);
  const days = useNutritionDays(start, end);

  return (
    <Screen title="Log" subtitle="Meals you entered, with nutrients from USDA FoodData Central and their edit history.">
      <Button testID="photo-meal" title="Photograph a meal" onPress={() => router.push('/meals/photo')} />
      <Button testID="add-meal" title="Add a meal by hand" kind="secondary" onPress={() => router.push('/meals/add')} />
      {meals.isLoading ? <Txt variant="bodySmall">Loading…</Txt> : null}
      {meals.error ? <Txt variant="bodySmall">{meals.error.message}</Txt> : null}
      {meals.data && meals.data.length === 0 ? (
        <Card>
          <Txt variant="bodySmall">No meals in the last {DAYS} days yet.</Txt>
        </Card>
      ) : null}
      {days.data?.days.map((d) => (
        <Card key={d.date} testID={`day-${d.date}`}>
          <Txt variant="heading">{dayTitle(d.date, end, yesterday)}</Txt>
          <TotalsSummary totals={d.totals} />
          {meals.data
            ?.filter((m) => m.local_date === d.date)
            .map((m) => (
              <MealCard
                key={m.meal_id}
                meal={m}
                onPress={() => router.push({ pathname: '/meals/[id]', params: { id: m.meal_id } })}
              />
            ))}
        </Card>
      ))}
      <ComingSoon what="Activity, sleep and weight" increment="Increment 5" />
    </Screen>
  );
}
