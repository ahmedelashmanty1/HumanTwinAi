/** Twin history (FR35): each version with what changed and links to the records behind it. */
import type { TwinChange, TwinVersion } from '@humantwin/api-client';
import { useRouter, type Href } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { ANSWER_LABEL } from '@/components/feedback';
import { goalLabel } from '@/components/profile';
import { Card, Txt } from '@/components/ui';
import { formatMinutes, levelLabel } from '@/lib/records';
import { colors, minTouch, radius, space } from '@/theme/tokens';

const SECTION: Record<string, string> = {
  person: 'About you',
  context: 'Budget and place',
  allergies: 'Allergies',
  conditions: 'Conditions',
  preferences: 'Food preferences',
  goals: 'Goals',
  labs: 'Lab results',
  medications: 'Medicines',
  intake: 'Meals',
  lifestyle: 'Daily records',
  feedback: 'Your answers',
};

const SOURCE: Record<string, { label: string; href: (id: string) => Href }> = {
  user: { label: 'Profile', href: () => '/profile/about' },
  health_profile: { label: 'Profile', href: () => '/profile/about' },
  daily_record: { label: 'Record', href: (id) => ({ pathname: '/records/[id]', params: { id } }) },
  allergy: { label: 'Allergy', href: () => '/profile/allergies' },
  health_condition: { label: 'Condition', href: () => '/profile/conditions' },
  preference: { label: 'Preference', href: () => '/profile/preferences' },
  goal: { label: 'Goal', href: () => '/profile/goals' },
  lab_result: { label: 'Lab result', href: () => '/profile/labs' },
  medication: { label: 'Medicine', href: (id) => ({ pathname: '/medications/[id]', params: { id } }) },
  meal: { label: 'Meal', href: (id) => ({ pathname: '/meals/[id]', params: { id } }) },
};

function show(value: unknown): string {
  if (value === null || value === undefined || value === '') return 'unknown';
  if (typeof value === 'object') {
    const v = value as Record<string, unknown>;
    return String(v.name ?? v.allergen ?? v.test_name ?? v.goal_type ?? JSON.stringify(v));
  }
  return String(value);
}

/** One day of intake in the twin: "3 meals, 1,450 kcal" (energy "at least" when some foods had no value). */
function intakeDay(v: unknown): string {
  const d = (v ?? {}) as { meals?: number; energy_kcal?: string | null; complete?: boolean };
  const meals = `${d.meals ?? 0} ${d.meals === 1 ? 'meal' : 'meals'}`;
  if (d.energy_kcal === null || d.energy_kcal === undefined) return `${meals}, energy unknown`;
  const kcal = `${Math.round(Number(d.energy_kcal)).toLocaleString('en-US')} kcal`;
  return `${meals}, ${d.complete ? '' : 'at least '}${kcal}`;
}

type Lifestyle = {
  activity_level?: string;
  steps?: string;
  exercise_min?: string;
  exercise_km?: string;
  sleep_min?: string;
  stress?: string;
  energy?: string;
  symptoms?: { name: string }[];
  routines?: string[];
};

/** One day of daily records in the twin: "slept 8 h, 30 min exercise". Only what was recorded is named. */
function lifestyleDay(v: unknown): string {
  const d = (v ?? {}) as Lifestyle;
  const parts = [
    d.sleep_min && `slept ${formatMinutes(Number(d.sleep_min))}`,
    d.exercise_min && `${formatMinutes(Number(d.exercise_min))} exercise`,
    d.exercise_km && `${d.exercise_km} km`,
    d.steps && `${Number(d.steps).toLocaleString('en-US')} steps`,
    d.activity_level && levelLabel(d.activity_level).toLowerCase(),
    d.stress && `stress ${d.stress} of 10`,
    d.energy && `energy ${d.energy} of 10`,
    ...(d.symptoms ?? []).map((s) => s.name),
    ...(d.routines ?? []),
  ].filter(Boolean);
  return parts.length ? parts.join(', ') : 'no records';
}

export function describeChange(c: TwinChange): string {
  if (c.section === 'lifestyle') {
    const day = new Date(`${c.label}T12:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
    return c.change === 'added'
      ? `${day}: ${lifestyleDay(c.after)}`
      : `${day}: ${lifestyleDay(c.before)} → ${lifestyleDay(c.after)}`;
  }
  if (c.section === 'feedback') {
    const { answer } = (c.after ?? {}) as { answer?: keyof typeof ANSWER_LABEL };
    return `${c.label}: ${answer ? ANSWER_LABEL[answer] : 'answered'}`;
  }
  if (c.section === 'intake') {
    const day = new Date(`${c.label}T12:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
    if (c.change === 'removed') return `${day}: no meals`;
    return c.change === 'added'
      ? `${day}: ${intakeDay(c.after)}`
      : `${day}: ${intakeDay(c.before)} → ${intakeDay(c.after)}`;
  }
  const label = c.section === 'goals' ? goalLabel(c.label) : c.label;
  if (c.change === 'added') return `+ ${label}`;
  if (c.change === 'removed') return `− ${label}`;
  if (c.section === 'medications' || c.section === 'goals' || c.section === 'labs') return `~ ${label} updated`;
  return `${c.label}: ${show(c.before)} → ${show(c.after)}`;
}

export function VersionCard({ version, current }: { version: TwinVersion; current: boolean }) {
  const router = useRouter();
  const bySection = new Map<string, TwinChange[]>();
  for (const c of version.changes) bySection.set(c.section, [...(bySection.get(c.section) ?? []), c]);
  const links = new Map<string, { label: string; href: Href }>();
  for (const s of version.sources) {
    const src = SOURCE[s.record_type];
    if (src)
      links.set(
        ['medication', 'meal', 'daily_record'].includes(s.record_type) ? `${s.record_type}:${s.record_id}` : src.label,
        {
          label: src.label,
          href: src.href(s.record_id),
        },
      );
  }
  return (
    <Card testID={`version-${version.version}`}>
      <View style={styles.head}>
        <Txt variant="heading">Version {version.version}</Txt>
        {current ? (
          <Txt variant="caption" style={styles.current}>
            current
          </Txt>
        ) : null}
      </View>
      <Txt variant="caption">
        {new Date(version.created_at).toLocaleString()} · {version.reason ?? 'Change'}
      </Txt>
      {[...bySection.entries()].map(([section, changes]) => (
        <View key={section} style={{ gap: 2 }}>
          <Txt variant="caption" style={{ color: colors.ink }}>
            {SECTION[section] ?? section}
          </Txt>
          {changes.map((c, i) => (
            <Txt key={i} variant="bodySmall">
              {describeChange(c)}
            </Txt>
          ))}
        </View>
      ))}
      {links.size > 0 ? (
        <View style={styles.links}>
          {[...links.entries()].map(([k, l]) => (
            <Pressable key={k} accessibilityRole="link" onPress={() => router.push(l.href)} style={styles.link}>
              <Txt variant="caption" style={{ color: colors.twin }}>
                {l.label} →
              </Txt>
            </Pressable>
          ))}
        </View>
      ) : null}
    </Card>
  );
}

const styles = StyleSheet.create({
  head: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  current: {
    color: colors.twin,
    backgroundColor: colors.surfaceAlt,
    paddingHorizontal: space.sm,
    borderRadius: radius.chip,
    overflow: 'hidden',
  },
  links: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  link: { minHeight: minTouch, justifyContent: 'center', paddingHorizontal: space.sm },
});
