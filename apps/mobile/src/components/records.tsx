/** Daily records (INC-05): the quick-add box, one form for every kind, and the row shown in the timeline. */
import type { DailyRecord, DailyRecordIn, QuickAdd as QuickAddResult } from '@humantwin/api-client';
import { useRouter, type Href } from 'expo-router';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { Button, Choice, Field, FormError, Notice, SavedNote } from '@/components/form';
import { Card, Txt } from '@/components/ui';
import { localIso } from '@/lib/meals';
import { parseQuickAdd, useAddRecords, useExercises, useIdempotencyKey } from '@/lib/queries';
import {
  KINDS,
  LEVELS,
  describeProposal,
  draftToBody,
  estimateLine,
  recordTitle,
  recordValue,
  type RecordDraft,
} from '@/lib/records';
import { colors, fonts, minTouch, space } from '@/theme/tokens';

const HINT: Record<NonNullable<QuickAddResult['hint']>, { text: string; label: string; href: Href }> = {
  meal: { text: 'This sounds like a meal. Meals have their own screen.', label: 'Add a meal', href: '/meals/add' },
  allergy: {
    text: 'Allergies decide what can be suggested, so they are entered on their own screen.',
    label: 'Open allergies',
    href: '/profile/allergies',
  },
  medicine: {
    text: 'Medicines need the exact product, so they are entered on their own screen.',
    label: 'Open medicines',
    href: '/medications',
  },
};

export function useExerciseLabel() {
  const list = useExercises();
  return (key: string) => list.data?.find((e) => e.key === key)?.label ?? key;
}

/** One sentence -> what was understood -> Save. Nothing is saved before the user agrees. */
export function QuickAdd() {
  const router = useRouter();
  const save = useAddRecords();
  const idem = useIdempotencyKey();
  const exerciseLabel = useExerciseLabel();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [times, setTimes] = useState<Record<number, string>>({});
  const [found, setFound] = useState<QuickAddResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  const understand = async () => {
    setBusy(true);
    setError(null);
    setVersion(undefined);
    try {
      setFound(await parseQuickAdd(text.trim(), localIso(new Date())));
      setTimes({});
      idem.renew();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not read this. Try again.');
    } finally {
      setBusy(false);
    }
  };
  const needsTime = (r: QuickAddResult['records'][number]) =>
    r.record_type === 'exercise' && !r.minutes && !!r.distance_km;
  const confirm = async () => {
    let bad = false;
    const records = (found?.records ?? []).map((r, i) => {
      const typed = times[i]?.trim();
      if (!needsTime(r) || !typed) return r;
      const minutes = Number(typed);
      if (!(Number.isInteger(minutes) && minutes >= 1 && minutes <= 1440)) bad = true;
      return { ...r, minutes };
    }) as DailyRecordIn[];
    setError(bad ? 'Enter the minutes as a whole number, or leave it empty.' : null);
    if (bad) return;
    const saved = await save.mutateAsync({ records, key: idem.key }).catch(() => null);
    if (!saved) return; // the sentence and the proposal stay for another try
    setVersion(saved.twin_version);
    setFound(null);
    setText('');
  };
  const hint = found?.hint ? HINT[found.hint] : null;

  return (
    <Card testID="quick-add">
      <Txt variant="heading">Quick add</Txt>
      <Field
        testID="quick-text"
        label="Tell your twin, in English or Arabic"
        placeholder="I slept 6 hours · مشيت ٣٠ دقيقة"
        value={text}
        maxLength={300}
        onChangeText={(t) => {
          setText(t);
          setFound(null);
        }}
        onSubmitEditing={() => (text.trim() ? void understand() : undefined)}
        returnKeyType="done"
      />
      {found?.records.length ? (
        <Notice>
          <Txt variant="bodySmall" style={styles.strong}>
            Save this?
          </Txt>
          {found.records.map((r, i) => (
            <View key={i} style={{ gap: space.xs }}>
              <Txt variant="body" testID={`proposal-${i}`}>
                {describeProposal(r, exerciseLabel)}
              </Txt>
              {needsTime(r) ? (
                <Field
                  testID={`minutes-${i}`}
                  label="How long did it take? Minutes (optional)"
                  hint="Needed only to estimate the energy used."
                  keyboardType="number-pad"
                  value={times[i] ?? ''}
                  onChangeText={(t) => setTimes({ ...times, [i]: t })}
                />
              ) : null}
            </View>
          ))}
          {found.read_by === 'model' ? (
            <Txt variant="caption">Read by a language model. Check it before you save.</Txt>
          ) : null}
          <FormError message={save.error?.message} />
          <Button testID="quick-save" title="Save" busy={save.isPending} onPress={() => void confirm()} />
          <Button title="Not what I meant" kind="quiet" onPress={() => setFound(null)} />
        </Notice>
      ) : (
        <Button
          testID="quick-understand"
          title="Continue"
          kind="secondary"
          busy={busy}
          disabled={!text.trim()}
          onPress={() => void understand()}
        />
      )}
      {found?.message ? <Notice tone="warn">{found.message}</Notice> : null}
      {hint ? (
        <Notice>
          <Txt variant="bodySmall">{hint.text}</Txt>
          <Button title={hint.label} kind="secondary" onPress={() => router.push(hint.href)} />
        </Notice>
      ) : null}
      <FormError message={error} />
      <SavedNote version={version} />
      <Button
        testID="open-record-form"
        title="Use a form instead"
        kind="quiet"
        onPress={() => router.push('/records/add')}
      />
    </Card>
  );
}

const SCORES = Array.from({ length: 11 }, (_, i) => ({ value: String(i), label: String(i) }));

export function RecordForm({
  initial,
  fixedKind = false,
  timeKnown = true,
  submitLabel,
  busy,
  error,
  onSubmit,
}: {
  initial: RecordDraft;
  fixedKind?: boolean;
  timeKnown?: boolean;
  submitLabel: string;
  busy: boolean;
  error?: string | null;
  onSubmit: (body: DailyRecordIn) => void;
}) {
  const [d, setD] = useState(initial);
  const [problem, setProblem] = useState<string | null>(null);
  const exercises = useExercises();
  const set = (patch: Partial<RecordDraft>) => {
    setProblem(null);
    setD({ ...d, ...patch });
  };
  const k = d.kind;
  const sleep = k === 'sleep';
  const submit = () => {
    const r = draftToBody(d, new Date(), timeKnown || d.time !== initial.time);
    setProblem(r.error);
    if (r.body) onSubmit(r.body);
  };

  return (
    <Card>
      {fixedKind ? null : (
        <Choice
          label="What do you want to record?"
          options={KINDS}
          value={k}
          onChange={(v) => v && set({ kind: v, value: '', distance: '', score: null, name: '' })}
        />
      )}
      {k === 'weight' ? (
        <Field
          testID="value"
          label="Weight (kg)"
          keyboardType="decimal-pad"
          value={d.value}
          onChangeText={(value) => set({ value })}
        />
      ) : null}
      {k === 'steps' ? (
        <Field
          testID="value"
          label="Steps"
          hint="The day’s total so far. Entering it again replaces it."
          keyboardType="number-pad"
          value={d.value}
          onChangeText={(value) => set({ value })}
        />
      ) : null}
      {k === 'activity' ? (
        <Choice label="How active was the day?" options={LEVELS} value={d.level} onChange={(level) => set({ level })} />
      ) : null}
      {k === 'exercise' ? (
        <>
          <Choice
            label="Exercise"
            options={[
              ...(exercises.data ?? []).map((e) => ({ value: e.key, label: e.label })),
              { value: 'other', label: 'Something else' },
            ]}
            value={d.exercise}
            onChange={(exercise) => set({ exercise })}
          />
          {d.exercise === 'other' ? (
            <Field
              testID="name"
              label="Name"
              hint="Saved without an energy estimate: there is no published value for it here."
              value={d.name}
              onChangeText={(name) => set({ name })}
            />
          ) : null}
          <Field
            testID="value"
            label="Minutes"
            hint="Fill in the minutes, the distance, or both."
            keyboardType="number-pad"
            value={d.value}
            onChangeText={(value) => set({ value })}
          />
          <Field
            testID="distance"
            label="Distance (km)"
            keyboardType="decimal-pad"
            value={d.distance}
            onChangeText={(distance) => set({ distance })}
          />
        </>
      ) : null}
      {k === 'symptom' || k === 'routine' ? (
        <Field
          testID="name"
          label={k === 'symptom' ? 'Symptom' : 'Routine or habit'}
          placeholder={k === 'symptom' ? 'e.g. headache' : 'e.g. fasting, night shift'}
          maxLength={100}
          value={d.name}
          onChangeText={(name) => set({ name })}
        />
      ) : null}
      {k === 'stress' || k === 'energy' || k === 'symptom' ? (
        <Choice
          label={k === 'symptom' ? 'How strong? (optional)' : 'From 0 (none) to 10 (highest), as you feel it'}
          options={SCORES}
          value={d.score}
          onChange={(score) => set({ score })}
          clearable
        />
      ) : null}
      {sleep ? (
        <>
          <Choice
            label="What do you know?"
            options={[
              { value: 'times', label: 'Both times' },
              { value: 'duration', label: 'Only how long' },
            ]}
            value={d.onlyDuration ? 'duration' : 'times'}
            onChange={(v) => set({ onlyDuration: v === 'duration', value: '' })}
          />
          {d.onlyDuration ? (
            <Field
              testID="value"
              label="Hours slept"
              placeholder="6.5"
              keyboardType="decimal-pad"
              value={d.value}
              onChangeText={(value) => set({ value })}
            />
          ) : (
            <View style={styles.pair}>
              <View style={{ flex: 1 }}>
                <Field
                  testID="asleep"
                  label="Fell asleep"
                  placeholder="23:00"
                  value={d.asleep}
                  onChangeText={(asleep) => set({ asleep })}
                />
              </View>
              <View style={{ flex: 1 }}>
                <Field
                  testID="woke"
                  label="Woke up"
                  placeholder="07:00"
                  value={d.time}
                  onChangeText={(time) => set({ time })}
                />
              </View>
            </View>
          )}
          <Field
            testID="date"
            label="Day you woke up"
            hint="A night counts on this day."
            value={d.date}
            onChangeText={(date) => set({ date })}
          />
        </>
      ) : (
        <View style={styles.pair}>
          <View style={{ flex: 3 }}>
            <Field
              testID="date"
              label="Date"
              placeholder="YYYY-MM-DD"
              value={d.date}
              onChangeText={(date) => set({ date })}
            />
          </View>
          <View style={{ flex: 2 }}>
            <Field
              testID="time"
              label={k === 'exercise' ? 'Started' : 'Time'}
              placeholder="HH:MM"
              value={d.time}
              onChangeText={(time) => set({ time })}
            />
          </View>
        </View>
      )}
      <FormError message={problem ?? error} />
      <Button testID="save-record" title={submitLabel} busy={busy} onPress={submit} />
    </Card>
  );
}

export function RecordRow({ record, onPress }: { record: DailyRecord; onPress: () => void }) {
  const estimate = estimateLine(record);
  return (
    <Pressable testID={`record-${record.record_id}`} accessibilityRole="button" onPress={onPress} style={styles.row}>
      <View style={styles.line}>
        <Txt variant="bodySmall" style={[styles.strong, { flex: 1 }]}>
          {recordTitle(record)}
        </Txt>
        <Txt variant="bodySmall">{recordValue(record)}</Txt>
      </View>
      {estimate && record.estimate?.kcal !== null ? <Txt variant="caption">{estimate}</Txt> : null}
    </Pressable>
  );
}

const styles = StyleSheet.create({
  strong: { color: colors.ink, fontFamily: fonts.bodySemi },
  pair: { flexDirection: 'row', gap: space.sm },
  row: {
    minHeight: minTouch,
    justifyContent: 'center',
    paddingVertical: space.sm,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  line: { flexDirection: 'row', gap: space.sm },
});
