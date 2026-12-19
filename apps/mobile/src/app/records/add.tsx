import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';

import { Button, SavedNote } from '@/components/form';
import { RecordForm } from '@/components/records';
import { Page } from '@/components/ui';
import { useAddRecords, useIdempotencyKey } from '@/lib/queries';
import { KINDS, emptyDraft, type RecordKind } from '@/lib/records';

export default function AddRecordScreen() {
  const router = useRouter();
  const { kind } = useLocalSearchParams<{ kind?: string }>();
  const add = useAddRecords();
  const idem = useIdempotencyKey();
  const [start] = useState(() =>
    emptyDraft(KINDS.some((k) => k.value === kind) ? (kind as RecordKind) : 'weight', new Date()),
  );
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  if (version !== undefined) {
    return (
      <Page>
        <SavedNote version={version} />
        <Button title="Add another" kind="secondary" onPress={() => setVersion(undefined)} />
        <Button testID="done" title="Done" onPress={() => router.back()} />
      </Page>
    );
  }
  return (
    <Page intro="Record only what you know. Anything you leave out stays unknown.">
      <RecordForm
        initial={start}
        submitLabel="Save"
        busy={add.isPending}
        error={add.error?.message}
        onSubmit={async (body) => {
          const r = await add.mutateAsync({ records: [body], key: idem.key }).catch(() => null);
          if (!r) return; // the same key again: a retry never saves twice
          idem.renew();
          setVersion(r.twin_version);
        }}
      />
    </Page>
  );
}
