/** FR02: optional lab results, always with value, unit and date. A correction keeps the old value in history. */
import type { Lab, LabIn } from '@humantwin/api-client';
import { useState } from 'react';

import { Button, Field, FormError, parseDate, parseNumber, SavedNote } from '@/components/form';
import { Card, Page, Txt } from '@/components/ui';
import { useAddLab, useCorrectLab, useIdempotencyKey, useProfile } from '@/lib/queries';

type Draft = { name: string; value: string; unit: string; date: string };
const empty: Draft = { name: '', value: '', unit: '', date: '' };

function toBody(d: Draft): { body: LabIn | null; error: string | null } {
  const value = parseNumber(d.value);
  const date = parseDate(d.date);
  if (!d.name.trim()) return { body: null, error: 'Enter the test name.' };
  if (value === undefined || Number.isNaN(value)) return { body: null, error: 'Enter the result as a number.' };
  if (!d.unit.trim()) return { body: null, error: 'Enter the unit, exactly as on the report.' };
  if (!date) return { body: null, error: 'Enter the test date as YYYY-MM-DD.' };
  return { body: { test_name: d.name.trim(), value, unit: d.unit.trim(), test_date: date }, error: null };
}

export default function LabsScreen() {
  const profile = useProfile();
  const add = useAddLab();
  const correct = useCorrectLab();
  const idem = useIdempotencyKey();
  const [editing, setEditing] = useState<Lab | 'new' | null>(null);
  const [draft, setDraft] = useState<Draft>(empty);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  const submit = async () => {
    const { body, error: e } = toBody(draft);
    setError(e);
    if (!body) return;
    try {
      const saved =
        editing === 'new'
          ? await add.mutateAsync({ body, key: idem.key })
          : await correct.mutateAsync({ id: (editing as Lab).lab_result_id, body });
      if (editing === 'new') idem.renew();
      setVersion(saved.twin_version);
      setEditing(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not save.');
    }
  };

  const labs = profile.data?.labs ?? [];
  return (
    <Page intro="Optional. Results you do not enter stay unknown.">
      {labs.map((l) => (
        <Card key={l.lab_result_id}>
          <Txt variant="heading">{l.test_name}</Txt>
          <Txt variant="number">
            {l.value} <Txt variant="bodySmall">{l.unit}</Txt>
          </Txt>
          <Txt variant="caption">Tested {l.test_date}</Txt>
          <Button
            title="Correct"
            kind="secondary"
            onPress={() => {
              setEditing(l);
              setDraft({ name: l.test_name, value: String(l.value), unit: l.unit, date: l.test_date });
              setVersion(undefined);
            }}
          />
        </Card>
      ))}
      {editing ? (
        <Card>
          <Txt variant="heading">{editing === 'new' ? 'Add a result' : 'Correct this result'}</Txt>
          <Field
            label="Test"
            placeholder="e.g. HbA1c"
            value={draft.name}
            onChangeText={(name) => setDraft({ ...draft, name })}
          />
          <Field
            label="Result"
            keyboardType="decimal-pad"
            value={draft.value}
            onChangeText={(value) => setDraft({ ...draft, value })}
          />
          <Field
            label="Unit"
            placeholder="e.g. %, mmol/L"
            value={draft.unit}
            onChangeText={(unit) => setDraft({ ...draft, unit })}
          />
          <Field
            label="Test date"
            placeholder="YYYY-MM-DD"
            value={draft.date}
            onChangeText={(date) => setDraft({ ...draft, date })}
          />
          <FormError message={error} />
          <Button testID="save" title="Save result" onPress={submit} busy={add.isPending || correct.isPending} />
          <Button title="Cancel" kind="quiet" onPress={() => setEditing(null)} />
        </Card>
      ) : (
        <Button
          testID="add-lab"
          title="Add a lab result"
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
