import { useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, FormError, Notice, SavedNote } from '@/components/form';
import { SourceLink, StatusPill } from '@/components/meal';
import { RecordForm } from '@/components/records';
import { Card, Page, Txt } from '@/components/ui';
import { useCorrectRecord, useDailyRecord, useDeleteRecord, useIdempotencyKey } from '@/lib/queries';
import { draftFromRecord, estimateLine, recordTitle, recordValue } from '@/lib/records';
import { colors, space } from '@/theme/tokens';

export default function RecordScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const record = useDailyRecord(id);
  const correct = useCorrectRecord();
  const remove = useDeleteRecord();
  const idem = useIdempotencyKey();
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  if (record.isLoading) return <Page intro="Loading…" />;
  if (!record.data) return <Page intro={record.error?.message ?? 'Not found.'} />;
  const r = record.data;

  if (editing) {
    return (
      <Page intro="Your change is saved as a correction. The earlier value stays in the history.">
        <RecordForm
          initial={draftFromRecord(r)}
          fixedKind
          timeKnown={r.time_known}
          submitLabel="Save correction"
          busy={correct.isPending}
          error={correct.error?.message}
          onSubmit={async (body) => {
            const saved = await correct.mutateAsync({ id: r.record_id, body, key: idem.key }).catch(() => null);
            if (!saved) return;
            idem.renew();
            setEditing(false);
            setVersion(saved.twin_version);
            router.setParams({ id: saved.records[0].record_id });
          }}
        />
        <Button title="Cancel" kind="quiet" onPress={() => setEditing(false)} />
      </Page>
    );
  }

  return (
    <Page>
      <SavedNote version={version} />
      <Card testID="record-detail">
        <Txt variant="title">{recordTitle(r)}</Txt>
        <Txt variant="number">{recordValue(r)}</Txt>
        <Txt variant="caption">
          {r.local_date} · {r.basis}
        </Txt>
        <StatusPill status={r.status} />
      </Card>
      {r.estimate ? (
        <Card testID="estimate">
          <Txt variant="heading">Energy used</Txt>
          {r.estimate.kcal !== null ? <Txt variant="body">{estimateLine(r)}</Txt> : null}
          <Txt variant="bodySmall">{r.estimate.method}</Txt>
          {r.estimate.source ? <SourceLink url={r.estimate.source.url} label={r.estimate.source.name} /> : null}
        </Card>
      ) : null}
      {r.history.length > 1 ? (
        <Card testID="record-history">
          <Txt variant="heading">History</Txt>
          {r.history.map((h) => (
            <View key={h.record_id} style={{ gap: 2, paddingVertical: space.xs }}>
              <Txt variant="bodySmall" style={{ color: h.record_id === r.record_id ? colors.twin : colors.ink }}>
                {recordValue(h)} · {h.status}
              </Txt>
              <Txt variant="caption">Entered {new Date(h.entry_time).toLocaleString()}</Txt>
            </View>
          ))}
        </Card>
      ) : null}
      {r.status === 'current' ? (
        <>
          <Button testID="edit-record" title="Correct this" kind="secondary" onPress={() => setEditing(true)} />
          {confirmDelete ? (
            <Notice tone="warn">
              <Txt variant="bodySmall">Delete this record? It stops counting, and stays in your twin history.</Txt>
              <FormError message={remove.error?.message} />
              <Button
                testID="confirm-delete"
                title="Delete record"
                busy={remove.isPending}
                onPress={async () => {
                  const gone = await remove.mutateAsync(r.record_id).catch(() => null);
                  if (gone) router.back();
                }}
              />
              <Button title="Keep it" kind="quiet" onPress={() => setConfirmDelete(false)} />
            </Notice>
          ) : (
            <Button testID="delete-record" title="Delete" kind="quiet" onPress={() => setConfirmDelete(true)} />
          )}
        </>
      ) : null}
    </Page>
  );
}
