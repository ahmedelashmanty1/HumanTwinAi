/** Medication add/correct flow with the exact-product picker (R6) and label source text (R7). */
import type { Medication, MedicationIn, MedicationLookup } from '@humantwin/api-client';
import * as WebBrowser from 'expo-web-browser';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { Button, Choice, Field, FormError, Notice, Pill, parseDate } from '@/components/form';
import { Card, Txt } from '@/components/ui';
import { lookupMedication } from '@/lib/queries';
import { colors, fonts, minTouch, radius, space } from '@/theme/tokens';

const ROUTES: { value: MedicationIn['route'] & string; label: string }[] = [
  { value: 'oral', label: 'By mouth' },
  { value: 'injection', label: 'Injection' },
  { value: 'topical', label: 'On the skin' },
  { value: 'ophthalmic', label: 'Eye' },
  { value: 'otic', label: 'Ear' },
  { value: 'unknown', label: 'Not sure' },
];

export function statusPill(status: Medication['matching_status']) {
  switch (status) {
    case 'CONFIRMED':
      return <Pill text="Exact product confirmed" tone="ok" />;
    case 'NEEDS_PRODUCT':
      return <Pill text="Unresolved: choose the exact product" tone="warn" />;
    case 'NO_LABEL_COVERAGE':
      return <Pill text="Unresolved: no label data yet" tone="warn" />;
    case 'ROUTE_OUT_OF_SCOPE':
      return <Pill text="Food checks do not apply" />;
    default:
      return <Pill text="Unresolved: name not recognised" tone="warn" />;
  }
}

function labelDate(value: string | null | undefined) {
  return value ? new Date(`${value}T00:00:00Z`).toLocaleDateString(undefined, { timeZone: 'UTC' }) : null;
}

export function LabelCard({ medication }: { medication: Medication }) {
  if (!medication.label) return null;
  const { statements, note } = medication.label;
  return (
    <Card>
      <Txt variant="heading">From the product label</Txt>
      <Notice>{note}</Notice>
      {statements.length === 0 ? (
        <Txt variant="bodySmall">This label has no meal-timing text in the knowledge graph.</Txt>
      ) : (
        statements.map((s, i) => (
          <View key={i} style={styles.statement}>
            <Txt variant="caption">{s.section.replace(/_/g, ' ')}</Txt>
            <Txt variant="body" style={styles.quote}>
              “{s.text}”
            </Txt>
            <Pressable
              accessibilityRole="link"
              onPress={() => WebBrowser.openBrowserAsync(s.source_url)}
              style={{ minHeight: minTouch, justifyContent: 'center' }}>
              <Txt variant="bodySmall" style={{ color: colors.twin }}>
                Source: DailyMed label{s.label_date ? ` (${labelDate(s.label_date)})` : ''} ↗
              </Txt>
            </Pressable>
          </View>
        ))
      )}
    </Card>
  );
}

export type MedicationDraft = {
  name: string;
  route: MedicationIn['route'] & string;
  productSetId: string | null;
  strength: string;
  schedule: string;
  food: string;
  start: string;
  end: string;
};

export function draftFrom(m?: Medication): MedicationDraft {
  return {
    name: m?.name ?? '',
    route: (m?.route as MedicationDraft['route']) ?? 'oral',
    productSetId: m?.product?.set_id ?? null,
    strength: m?.strength ?? '',
    schedule: m?.schedule ?? '',
    food: m?.food_instructions ?? '',
    start: m?.start_date ?? '',
    end: m?.end_date ?? '',
  };
}

export function draftToBody(d: MedicationDraft): { body: MedicationIn | null; error: string | null } {
  if (!d.name.trim()) return { body: null, error: 'Enter the medicine name.' };
  const start = parseDate(d.start);
  const end = parseDate(d.end);
  if (start === null || end === null) return { body: null, error: 'Dates as YYYY-MM-DD.' };
  return {
    body: {
      name: d.name.trim(),
      route: d.route,
      product_set_id: d.productSetId,
      strength: d.strength.trim() || null,
      schedule: d.schedule.trim() || null,
      food_instructions: d.food.trim() || null,
      start_date: start ?? null,
      end_date: end ?? null,
    },
    error: null,
  };
}

/** Name → lookup in the knowledge graph → choose the exact product → details. */
export function MedicationForm({
  initial,
  submitLabel,
  busy,
  error,
  onSubmit,
}: {
  initial?: Medication;
  submitLabel: string;
  busy: boolean;
  error?: string | null;
  onSubmit: (body: MedicationIn) => void;
}) {
  const [draft, setDraft] = useState<MedicationDraft>(() => draftFrom(initial));
  const [lookup, setLookup] = useState<MedicationLookup | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const set = (patch: Partial<MedicationDraft>) => setDraft((d) => ({ ...d, ...patch }));

  const find = async () => {
    setSearching(true);
    setLookupError(null);
    try {
      const result = await lookupMedication(draft.name.trim(), draft.route);
      setLookup(result);
      if (!result.products.some((p) => p.set_id === draft.productSetId)) set({ productSetId: null });
    } catch (e) {
      setLookup(null);
      setLookupError(e instanceof Error ? e.message : 'The medicine database is not reachable.');
    } finally {
      setSearching(false);
    }
  };

  const submit = () => {
    const { body, error: err } = draftToBody(draft);
    setFormError(err);
    if (body) onSubmit(body);
  };

  return (
    <View style={{ gap: space.md }}>
      <Field
        testID="med-name"
        label="Medicine name"
        placeholder="e.g. metformin"
        autoCapitalize="none"
        value={draft.name}
        onChangeText={(name) => {
          set({ name, productSetId: null });
          setLookup(null);
        }}
      />
      <Choice
        label="How do you take it?"
        options={ROUTES}
        value={draft.route}
        onChange={(r) => set({ route: r ?? 'oral', productSetId: null })}
      />
      <Button
        testID="med-find"
        title="Find this medicine"
        kind="secondary"
        onPress={find}
        busy={searching}
        disabled={!draft.name.trim()}
      />
      <FormError message={lookupError} />

      {lookup ? (
        <Card testID="med-lookup">
          {lookup.drug ? <Txt variant="heading">{lookup.drug.name}</Txt> : null}
          {statusPill(lookup.matching_status)}
          <Txt variant="bodySmall">{lookup.message}</Txt>
          {lookup.candidates.length > 1 ? (
            <Txt variant="bodySmall">Several medicines match: {lookup.candidates.map((c) => c.name).join(', ')}.</Txt>
          ) : null}
          {lookup.products.length > 0 ? (
            <View style={{ gap: space.sm }} accessibilityRole="radiogroup">
              <Txt variant="caption" style={{ color: colors.ink, fontFamily: fonts.bodySemi }}>
                Exact product (check the box or the leaflet)
              </Txt>
              {lookup.products.map((p) => {
                const on = draft.productSetId === p.set_id;
                return (
                  <Pressable
                    key={p.set_id}
                    testID={`product-${p.set_id}`}
                    accessibilityRole="radio"
                    accessibilityState={{ checked: on }}
                    onPress={() => set({ productSetId: on ? null : p.set_id })}
                    style={[styles.product, on && styles.productOn]}>
                    <Txt variant="body">{p.title}</Txt>
                    <Txt variant="caption">
                      {[
                        p.formulation,
                        p.manufacturer.join(', '),
                        p.label_date ? `label ${labelDate(p.label_date)}` : null,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </Txt>
                  </Pressable>
                );
              })}
            </View>
          ) : null}
        </Card>
      ) : null}

      <Field
        label="Strength"
        placeholder="e.g. 500 mg"
        value={draft.strength}
        onChangeText={(strength) => set({ strength })}
      />
      <Field
        label="How you take it (as prescribed)"
        hint="Saved exactly as you write it. HumanTwin never changes a dose."
        placeholder="e.g. twice a day"
        value={draft.schedule}
        onChangeText={(schedule) => set({ schedule })}
      />
      <Field
        label="Food instructions you were given"
        placeholder="e.g. take with food"
        value={draft.food}
        onChangeText={(food) => set({ food })}
      />
      <Field label="Start date" placeholder="YYYY-MM-DD" value={draft.start} onChangeText={(start) => set({ start })} />
      <Field
        label="End date (if it has one)"
        placeholder="YYYY-MM-DD"
        value={draft.end}
        onChangeText={(end) => set({ end })}
      />

      {lookup?.products.length && !draft.productSetId ? (
        <Notice tone="warn">Without the exact product, checks for this medicine stay unresolved.</Notice>
      ) : null}
      <FormError message={formError ?? error} />
      <Button testID="med-save" title={submitLabel} onPress={submit} busy={busy} />
    </View>
  );
}

const styles = StyleSheet.create({
  statement: { gap: space.xs, borderLeftWidth: 3, borderLeftColor: colors.surfaceAlt, paddingLeft: space.sm },
  quote: { fontStyle: 'italic' },
  product: {
    minHeight: minTouch,
    padding: space.sm,
    borderRadius: radius.button,
    borderWidth: 1,
    borderColor: colors.border,
    gap: 2,
  },
  productOn: { borderColor: colors.twin, backgroundColor: colors.surfaceAlt },
});
