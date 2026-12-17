import { useRouter } from 'expo-router';

import { MedicationForm } from '@/components/medication';
import { Page } from '@/components/ui';
import { useAddMedication, useIdempotencyKey } from '@/lib/queries';

export default function AddMedicationScreen() {
  const router = useRouter();
  const add = useAddMedication();
  const idem = useIdempotencyKey(); // the same key for retries of this form (CI02)
  return (
    <Page>
      <MedicationForm
        submitLabel="Save medicine"
        busy={add.isPending}
        error={add.error?.message}
        onSubmit={async (body) => {
          const saved = await add.mutateAsync({ body, key: idem.key }).catch(() => null);
          if (saved) router.replace({ pathname: '/medications/[id]', params: { id: saved.medication.medication_id } });
        }}
      />
    </Page>
  );
}
