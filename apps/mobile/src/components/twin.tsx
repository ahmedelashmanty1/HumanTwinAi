/** Twin history (FR35): each version with what changed and links to the records behind it. */
import type { TwinChange, TwinVersion } from '@humantwin/api-client';
import { useRouter, type Href } from 'expo-router';
import { Pressable, StyleSheet, View } from 'react-native';

import { goalLabel } from '@/components/profile';
import { Card, Txt } from '@/components/ui';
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
};

const SOURCE: Record<string, { label: string; href: (id: string) => Href }> = {
  user: { label: 'Profile', href: () => '/profile/about' },
  health_profile: { label: 'Profile', href: () => '/profile/about' },
  daily_record: { label: 'Weight', href: () => '/profile/about' },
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

export function describeChange(c: TwinChange): string {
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
      links.set(['medication', 'meal'].includes(s.record_type) ? `${s.record_type}:${s.record_id}` : src.label, {
        label: src.label,
        href: src.href(s.record_id),
      });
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
