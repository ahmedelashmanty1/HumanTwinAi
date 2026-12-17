import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';

import { Button, Notice } from '@/components/form';
import { LabelCard, MedicationForm, statusPill } from '@/components/medication';
import { Card, Page, Txt } from '@/components/ui';
import { useCorrectMedication, useMedication } from '@/lib/queries';

export default function MedicationScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const med = useMedication(id);
  const correct = useCorrectMedication();
  const [editing, setEditing] = useState(false);

  if (med.isLoading) return <Page intro="Loading…" />;
  if (!med.data) return <Page intro={med.error?.message ?? 'Not found.'} />;
  const m = med.data;

  if (editing) {
    return (
      <Page intro="Your change is saved as a correction; the earlier record stays in your twin history.">
        <MedicationForm
          initial={m}
          submitLabel="Save correction"
          busy={correct.isPending}
          error={correct.error?.message}
          onSubmit={async (body) => {
            const saved = await correct.mutateAsync({ id: m.medication_id, body }).catch(() => null);
            if (saved) {
              setEditing(false);
              router.setParams({ id: saved.medication.medication_id });
            }
          }}
        />
      </Page>
    );
  }

  return (
    <Page>
      <Card testID="med-detail">
        <Txt variant="title">{m.product?.title ?? m.name}</Txt>
        {statusPill(m.matching_status)}
        <Txt variant="bodySmall">{m.message}</Txt>
        {m.product ? (
          <Txt variant="caption">
            {[m.product.formulation, m.product.manufacturer.join(', ')].filter(Boolean).join(' · ')}
          </Txt>
        ) : null}
      </Card>
      <Card>
        <Txt variant="heading">As you entered it</Txt>
        {(
          [
            ['Name', m.name],
            ['Strength', m.strength],
            ['How you take it', m.schedule],
            ['Food instructions', m.food_instructions],
            ['Started', m.start_date],
            ['Ends', m.end_date],
          ] as const
        ).map(([label, value]) => (
          <Txt key={label} variant="bodySmall">
            {label}: {value ?? 'not given'}
          </Txt>
        ))}
      </Card>
      <LabelCard medication={m} />
      {m.matching_status === 'NEEDS_PRODUCT' ? (
        <Notice tone="warn">Choose the exact product so checks for this medicine can run.</Notice>
      ) : null}
      <Button
        testID="edit-med"
        title={m.matching_status === 'NEEDS_PRODUCT' ? 'Choose the exact product' : 'Correct or add an end date'}
        kind="secondary"
        onPress={() => setEditing(true)}
      />
    </Page>
  );
}
