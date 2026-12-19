/** Feedback on a suggestion (FR33): what you did with it. It shapes the next request and never changes this one. */
import type { Feedback, FeedbackIn, Recommendation } from '@humantwin/api-client';
import { useState } from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { Button, Choice, Field, FormError, SavedNote } from '@/components/form';
import { Txt } from '@/components/ui';
import { localIso } from '@/lib/meals';
import { useIdempotencyKey, useSendFeedback } from '@/lib/queries';
import { colors, fonts, minTouch, radius, space } from '@/theme/tokens';

type Answer = FeedbackIn['answer'];
type Reason = FeedbackIn['reasons'][number];

export const ANSWER_LABEL: Record<Answer, string> = {
  followed: 'I ate this',
  partly: 'I ate part of it',
  declined: 'Not today',
};
const REASONS: { value: Reason; label: string }[] = [
  { value: 'not_hungry', label: 'Not hungry' },
  { value: 'no_time', label: 'No time' },
  { value: 'ate_something_else', label: 'Ate something else' },
  { value: 'no_ingredients', label: 'Missing ingredients' },
  { value: 'too_expensive', label: 'Too expensive' },
  { value: 'dont_like', label: 'I don’t like it' },
  { value: 'other', label: 'Other' },
];
const RATINGS = ['1', '2', '3', '4', '5'].map((v) => ({ value: v, label: v }));

/** "White rice, cooked" -> "White rice": the words that go to the dislikes list. */
export const foodTerm = (name: string) => name.split(/[,(]/)[0].trim();

function Toggles<T extends string>({
  label,
  options,
  chosen,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  chosen: T[];
  onChange: (next: T[]) => void;
}) {
  return (
    <View style={{ gap: space.xs }}>
      <Txt variant="caption" style={styles.label}>
        {label}
      </Txt>
      <View style={styles.chips}>
        {options.map((o) => {
          const on = chosen.includes(o.value);
          return (
            <Pressable
              key={o.value}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: on }}
              accessibilityLabel={o.label}
              onPress={() => onChange(on ? chosen.filter((x) => x !== o.value) : [...chosen, o.value])}
              style={[styles.chip, on && styles.chipOn]}>
              <Txt variant="bodySmall" style={{ color: on ? colors.surface : colors.ink }}>
                {o.label}
              </Txt>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

export function FeedbackPanel({ rec }: { rec: Recommendation }) {
  const send = useSendFeedback();
  const idem = useIdempotencyKey();
  const given: Feedback | null = rec.feedback;
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [reasons, setReasons] = useState<Reason[]>([]);
  const [dislikes, setDislikes] = useState<string[]>([]);
  const [rating, setRating] = useState<string | null>(null);
  const [comment, setComment] = useState('');
  const [log, setLog] = useState<'yes' | 'no'>('yes');
  const [at, setAt] = useState('');
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  const open = (a: Answer) => {
    setVersion(undefined);
    setAnswer(a);
    setAt(localIso(new Date()));
    // start from the earlier answer, so changing one thing does not lose the rest
    setReasons(given?.reasons ?? []);
    setRating(given?.rating ? String(given.rating) : null);
    setComment(given?.comment ?? '');
    setDislikes([]);
  };
  const submit = async () => {
    if (!answer) return;
    const body: FeedbackIn = {
      answer,
      at,
      reasons: answer === 'followed' ? [] : reasons,
      rating: rating ? Number(rating) : null,
      comment: comment.trim() || null,
      dislikes,
      add_to_log: answer === 'followed' && log === 'yes' && !given?.meal_id,
    };
    const saved = await send.mutateAsync({ id: rec.recommendation_id, body, key: idem.key }).catch(() => null);
    if (!saved) return; // what was typed stays, and a retry uses the same key and time
    idem.renew();
    setVersion(saved.twin_version);
    setAnswer(null);
  };
  const foods = [...new Set((rec.meal?.items ?? []).map((i) => foodTerm(i.name)))];

  if (!answer) {
    return (
      <View style={{ gap: space.sm }} testID="feedback">
        <Txt variant="bodySmall" style={styles.label}>
          {given ? `Your answer: ${ANSWER_LABEL[given.answer]}` : 'What did you do with it?'}
        </Txt>
        {given?.meal_id ? (
          <Txt variant="caption" testID="logged-note">
            {given.answer === 'followed'
              ? 'The meal was added to your log.'
              : 'The meal you added is still in your log and still counts. Correct or delete it on the Log tab.'}
          </Txt>
        ) : null}
        <SavedNote version={version} />
        {given ? <Txt variant="caption">Change your answer:</Txt> : null}
        <View style={styles.chips}>
          {(Object.keys(ANSWER_LABEL) as Answer[]).map((a) => (
            <View key={a} style={{ flexGrow: 1 }}>
              <Button
                testID={`answer-${a}`}
                kind={a === 'followed' && !given ? 'primary' : 'secondary'}
                title={ANSWER_LABEL[a]}
                onPress={() => open(a)}
              />
            </View>
          ))}
        </View>
      </View>
    );
  }
  return (
    <View style={{ gap: space.md }} testID="feedback-form">
      <Txt variant="heading">{ANSWER_LABEL[answer]}</Txt>
      {answer === 'followed' && !given?.meal_id ? (
        <Choice
          label="Add it to today’s meals with the portions shown?"
          options={[
            { value: 'yes', label: 'Yes, add it' },
            { value: 'no', label: 'No' },
          ]}
          value={log}
          onChange={(v) => v && setLog(v)}
        />
      ) : null}
      {answer === 'partly' ? (
        <Txt variant="caption">Add what you ate on the Log tab. The amounts are not guessed here.</Txt>
      ) : null}
      {answer !== 'followed' ? (
        <Toggles label="Why? (optional)" options={REASONS} chosen={reasons} onChange={setReasons} />
      ) : null}
      {answer !== 'followed' ? (
        <Toggles
          label="Anything here you don’t like? It is added to your dislikes. (optional)"
          options={foods.map((f) => ({ value: f, label: f }))}
          chosen={dislikes}
          onChange={setDislikes}
        />
      ) : null}
      <Choice label="Rating, 1 to 5 (optional)" options={RATINGS} value={rating} onChange={setRating} clearable />
      <Field label="Comment (optional)" value={comment} maxLength={500} onChangeText={setComment} multiline />
      <FormError message={send.error?.message} />
      <Button testID="send-feedback" title="Save my answer" busy={send.isPending} onPress={() => void submit()} />
      <Button title="Cancel" kind="quiet" onPress={() => setAnswer(null)} />
    </View>
  );
}

const styles = StyleSheet.create({
  label: { color: colors.ink, fontFamily: fonts.bodySemi },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  chip: {
    minHeight: minTouch,
    justifyContent: 'center',
    paddingHorizontal: space.md,
    borderRadius: radius.chip,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
  },
  chipOn: { backgroundColor: colors.twin, borderColor: colors.twin },
});
