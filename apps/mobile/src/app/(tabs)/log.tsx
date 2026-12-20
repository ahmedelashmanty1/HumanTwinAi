import { useRouter } from 'expo-router';
import { useMemo } from 'react';

import { Button } from '@/components/form';
import { MealCard, TotalsSummary } from '@/components/meal';
import { RecordRow } from '@/components/records';
import { Card, Screen, Txt } from '@/components/ui';
import { localDate } from '@/lib/meals';
import { useDailyRecords, useMeals, useNutritionDays } from '@/lib/queries';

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
  const records = useDailyRecords(start, end);
  const loaded = !!meals.data && !!days.data && !!records.data;
  const dates = [
    ...new Set([...(days.data?.days ?? []).map((d) => d.date), ...(records.data ?? []).map((r) => r.local_date)]),
  ].sort((a, b) => b.localeCompare(a));
  const error = meals.error ?? days.error ?? records.error;

  return (
    <Screen title="Log" subtitle="Your meals and daily records, with their edit history.">
      <Button testID="photo-meal" title="Photograph a meal" onPress={() => router.push('/meals/photo')} />
      <Button testID="add-meal" title="Add a meal by hand" kind="secondary" onPress={() => router.push('/meals/add')} />
      <Button
        testID="add-record"
        title="Add sleep, activity, weight…"
        kind="secondary"
        onPress={() => router.push('/records/add')}
      />
      {!loaded && !error ? <Txt variant="bodySmall">Loading…</Txt> : null}
      {error ? <Txt variant="bodySmall">{error.message}</Txt> : null}
      {loaded && dates.length === 0 ? (
        <Card>
          <Txt variant="bodySmall">Nothing recorded in the last {DAYS} days yet.</Txt>
        </Card>
      ) : null}
      {dates.map((date) => {
        const day = days.data?.days.find((d) => d.date === date);
        return (
          <Card key={date} testID={`day-${date}`}>
            <Txt variant="heading">{dayTitle(date, end, yesterday)}</Txt>
            {day ? <TotalsSummary totals={day.totals} /> : null}
            {meals.data
              ?.filter((m) => m.local_date === date)
              .map((m) => (
                <MealCard
                  key={m.meal_id}
                  meal={m}
                  onPress={() => router.push({ pathname: '/meals/[id]', params: { id: m.meal_id } })}
                />
              ))}
            {records.data
              ?.filter((r) => r.local_date === date)
              .map((r) => (
                <RecordRow
                  key={r.record_id}
                  record={r}
                  onPress={() => router.push({ pathname: '/records/[id]', params: { id: r.record_id } })}
                />
              ))}
          </Card>
        );
      })}
    </Screen>
  );
}
