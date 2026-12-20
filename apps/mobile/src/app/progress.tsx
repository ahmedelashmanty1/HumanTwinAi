/** Progress (UC21): what you recorded. Missing days are unknown; a reference is shown only with its source. */
import type { ProgressDay } from '@humantwin/api-client';
import { useRouter } from 'expo-router';
import { useMemo, useState } from 'react';
import { View } from 'react-native';

import { DayBars, WeightChart } from '@/components/charts';
import { Button, Choice, FormError, Notice } from '@/components/form';
import { SourceLink, TotalsSummary } from '@/components/meal';
import { Card, Page, Txt } from '@/components/ui';
import { findNutrient, localDate } from '@/lib/meals';
import { useProgress } from '@/lib/queries';
import { describeAverage, describeTarget, formatMinutes } from '@/lib/records';
import { colors, fonts } from '@/theme/tokens';

const strong = { color: colors.ink, fontFamily: fonts.bodySemi };
const count = (v: number, unit: string) => `${Math.round(v).toLocaleString('en-US')} ${unit}`;

export default function ProgressScreen() {
  const router = useRouter();
  const [span, setSpan] = useState<'7' | '30'>('7');
  const [start, end] = useMemo(() => {
    const now = new Date();
    return [localDate(new Date(now.getFullYear(), now.getMonth(), now.getDate() - Number(span) + 1)), localDate(now)];
  }, [span]);
  const progress = useProgress(start, end);
  const p = progress.data;
  const bars = (pick: (d: ProgressDay) => number | null, complete: (d: ProgressDay) => boolean = () => true) =>
    (p?.days ?? []).map((d) => ({ day: d.date, value: pick(d), complete: complete(d) }));
  const energy = (d: ProgressDay) => findNutrient(d.nutrition?.nutrients, 'energy_kcal');
  const charts = [
    {
      title: 'Energy eaten',
      bars: bars(
        (d) => energy(d)?.value ?? null,
        (d) => energy(d)?.complete ?? true,
      ),
      format: (v: number) => count(v, 'kcal'),
    },
    { title: 'Sleep', bars: bars((d) => d.sleep_min), format: formatMinutes },
    {
      title: 'Exercise',
      bars: bars(
        (d) => d.exercise_min,
        (d) => d.exercise_min_complete,
      ),
      format: formatMinutes,
    },
    { title: 'Steps', bars: bars((d) => d.steps), format: (v: number) => count(v, 'steps') },
  ].filter((c) => c.bars.some((b) => b.value !== null));
  const goal = p?.targets.find((t) => t.key === 'weight_kg')?.lower ?? null;
  const burned = p?.days.filter((d) => d.exercise_kcal_estimated !== null) ?? [];

  return (
    <Page intro="Only what you recorded. A day without a record is unknown, not zero.">
      <Choice
        label="Period"
        options={[
          { value: '7', label: 'Last 7 days' },
          { value: '30', label: 'Last 30 days' },
        ]}
        value={span}
        onChange={(v) => v && setSpan(v)}
      />
      {progress.isLoading ? <Txt variant="bodySmall">Loading…</Txt> : null}
      {progress.error ? (
        <Card>
          <FormError message={progress.error.message} />
          <Button title="Try again" kind="secondary" onPress={() => void progress.refetch()} />
        </Card>
      ) : null}
      {p ? (
        <>
          <Card testID="weight-card">
            <Txt variant="heading">Weight</Txt>
            {p.weights.length ? (
              <WeightChart
                points={p.weights.map((w) => ({
                  id: w.record_id,
                  at: w.measured_at,
                  day: w.local_date,
                  value: w.value_kg,
                }))}
                goal={goal}
              />
            ) : (
              <Txt variant="bodySmall">No weight recorded in this period.</Txt>
            )}
            <Button
              title="Add a weight"
              kind="secondary"
              onPress={() => router.push({ pathname: '/records/add', params: { kind: 'weight' } })}
            />
          </Card>

          <Card testID="daily-card">
            <Txt variant="heading">Day by day</Txt>
            {charts.length ? (
              charts.map((c) => <DayBars key={c.title} {...c} />)
            ) : (
              <Txt variant="bodySmall">Nothing recorded in this period yet.</Txt>
            )}
            {charts.length ? (
              <Txt variant="caption">
                A dash is a day with no record. A hollow bar is “at least”: some values are missing.
              </Txt>
            ) : null}
            {burned.length ? (
              <Txt variant="caption" testID="burned">
                Energy used in exercise, estimated:{' '}
                {count(
                  burned.reduce((s, d) => s + (d.exercise_kcal_estimated ?? 0), 0),
                  'kcal',
                )}
                {p.days.some((d) => !d.exercise_kcal_complete) ? ' (some exercises could not be estimated)' : ''}. Open
                an exercise in the Log to see how.
              </Txt>
            ) : null}
          </Card>

          <Card testID="averages-card">
            <Txt variant="heading">Totals and averages</Txt>
            {p.nutrition_total ? (
              <>
                <Txt variant="caption">
                  All logged meals, from {p.days_with_meals} of {p.days.length} days
                </Txt>
                <TotalsSummary totals={p.nutrition_total} testID="period" />
              </>
            ) : (
              <Txt variant="bodySmall">No meals logged in this period.</Txt>
            )}
            {p.averages.map((a) => (
              <View key={a.key}>
                <Txt variant="bodySmall" style={strong}>
                  {a.label}
                </Txt>
                <Txt variant="bodySmall">
                  {describeAverage(a)}
                  {a.days_left_out ? `; ${a.days_left_out} incomplete left out` : ''}
                </Txt>
              </View>
            ))}
            {p.averages.length ? (
              <Txt variant="caption">Averages use only days with a record. A day may have meals you did not log.</Txt>
            ) : null}
          </Card>

          <Card testID="targets-card">
            <Txt variant="heading">References</Txt>
            {p.targets.map((t) => (
              <View key={t.key} testID={`target-${t.key}`}>
                <Txt variant="bodySmall" style={strong}>
                  {t.label}: {describeTarget(t)}
                </Txt>
                <Txt variant="caption">{t.note}</Txt>
                {t.source.url ? (
                  <SourceLink url={t.source.url} label={t.source.name} />
                ) : (
                  <Txt variant="caption">{t.source.name}</Txt>
                )}
              </View>
            ))}
            {p.targets_missing ? <Notice>{p.targets_missing}</Notice> : null}
            <Txt variant="caption">For information, not medical advice.</Txt>
          </Card>

          <Card testID="adherence-card">
            <Txt variant="heading">Suggestions</Txt>
            <Txt variant="bodySmall">
              {p.recommendations.released} {p.recommendations.released === 1 ? 'meal' : 'meals'} suggested
              {p.recommendations.outdated ? ` (${p.recommendations.outdated} now outdated)` : ''}
            </Txt>
            {p.recommendations.released ? (
              <Txt variant="bodySmall" testID="adherence">
                {p.adherence.followed} eaten · {p.adherence.partly} partly · {p.adherence.declined} declined ·{' '}
                {p.adherence.unanswered} without an answer
              </Txt>
            ) : null}
            {p.recommendations.withheld + p.recommendations.needs_information + p.recommendations.incomplete ? (
              <Txt variant="caption">
                Ended without a meal: {p.recommendations.withheld} withheld, {p.recommendations.needs_information}{' '}
                missing information, {p.recommendations.incomplete} not finished
              </Txt>
            ) : null}
            <Txt variant="caption">A change after a suggestion does not prove the suggestion caused it.</Txt>
          </Card>
          <Button title="Twin versions" kind="secondary" onPress={() => router.push('/twin/history')} />
        </>
      ) : null}
    </Page>
  );
}
