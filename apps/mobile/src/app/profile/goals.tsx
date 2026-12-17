/** FR04: goals with dates and targets. Revising ends the old goal (kept in history) and starts a new one. */
import type { Goal } from '@humantwin/api-client';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, FormError, SavedNote } from '@/components/form';
import { GoalForm, goalLabel, goalToBody, type GoalDraft } from '@/components/profile';
import { Card, Page, Txt } from '@/components/ui';
import { useAddGoal, useEndGoal, useIdempotencyKey, useProfile, useReviseGoal } from '@/lib/queries';
import { space } from '@/theme/tokens';

const empty: GoalDraft = { type: null, target: '', date: '' };
const draftOf = (g: Goal): GoalDraft => ({
  type: g.goal_type as GoalDraft['type'],
  target: g.target_value != null ? String(g.target_value) : '',
  date: g.target_date ?? '',
});

export default function GoalsScreen() {
  const profile = useProfile();
  const add = useAddGoal();
  const revise = useReviseGoal();
  const end = useEndGoal();
  const idem = useIdempotencyKey();
  const [editing, setEditing] = useState<Goal | 'new' | null>(null);
  const [draft, setDraft] = useState<GoalDraft>(empty);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  const submit = async () => {
    const { body, error: e } = goalToBody(draft);
    setError(e);
    if (!body) return;
    try {
      const saved =
        editing === 'new'
          ? await add.mutateAsync({ body, key: idem.key })
          : await revise.mutateAsync({ id: (editing as Goal).goal_id, body });
      if (editing === 'new') idem.renew();
      setVersion(saved.twin_version);
      setEditing(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save.');
    }
  };

  const goals = profile.data?.goals ?? [];
  return (
    <Page intro="Your goal shapes later suggestions. Changing it keeps the old one in your twin history.">
      {goals.length === 0 && !editing ? <Txt variant="body">No goal yet: unknown.</Txt> : null}
      {goals.map((g) => (
        <Card key={g.goal_id}>
          <Txt variant="heading">{goalLabel(g.goal_type)}</Txt>
          <Txt variant="bodySmall">
            {[
              g.target_value != null ? `Target ${g.target_value} ${g.target_unit ?? ''}`.trim() : null,
              g.target_date ? `by ${g.target_date}` : null,
              g.effective_date ? `since ${g.effective_date}` : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </Txt>
          <View style={{ flexDirection: 'row', gap: space.sm }}>
            <Button
              title="Change"
              kind="secondary"
              onPress={() => {
                setEditing(g);
                setDraft(draftOf(g));
                setVersion(undefined);
              }}
            />
            <Button
              title="End goal"
              kind="quiet"
              busy={end.isPending}
              onPress={async () => {
                const saved = await end.mutateAsync(g.goal_id).catch(() => null);
                if (saved) setVersion(saved.twin_version);
              }}
            />
          </View>
        </Card>
      ))}
      {editing ? (
        <Card>
          <Txt variant="heading">{editing === 'new' ? 'New goal' : 'Change goal'}</Txt>
          <GoalForm value={draft} onChange={setDraft} />
          <FormError message={error} />
          <Button testID="save" title="Save goal" onPress={submit} busy={add.isPending || revise.isPending} />
          <Button title="Cancel" kind="quiet" onPress={() => setEditing(null)} />
        </Card>
      ) : (
        <Button
          testID="add-goal"
          title="Add a goal"
          kind="secondary"
          onPress={() => {
            setEditing('new');
            setDraft(empty);
            setVersion(undefined);
          }}
        />
      )}
      <SavedNote version={version} />
    </Page>
  );
}
