/** Phone health data (FR38): what is read and why, the user's choice, and the last import. */
import type { HealthImportResult } from '@humantwin/api-client';
import { useState } from 'react';

import { Button, FormError, Notice } from '@/components/form';
import { Card, Page, Txt } from '@/components/ui';
import { useAuth } from '@/lib/auth';
import { healthSource } from '@/lib/health/source';
import { saveHealth, syncHealth, useHealthState } from '@/lib/health/sync';
import { useRefreshAfterChange } from '@/lib/queries';

export function describeImport(r: HealthImportResult): string {
  const parts = [
    r.added && `${r.added} added`,
    r.updated && `${r.updated} updated`,
    r.unchanged && `${r.unchanged} already here`,
    r.kept_yours && `${r.kept_yours} left out because another entry already covers them`,
  ].filter(Boolean);
  return parts.length ? `${parts.join(', ')}.` : 'Nothing to import: the phone shared no records for these days.';
}

export default function PhoneHealthScreen() {
  const { user } = useAuth();
  const state = useHealthState();
  const refresh = useRefreshAfterChange();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<HealthImportResult | null>(null);
  const source = healthSource;
  const s = state.data;

  const run = async (connect: boolean) => {
    if (!source || !user) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      if (connect && !(await source.connect())) {
        setError('Nothing was allowed, so nothing is imported. You can keep adding records yourself.');
        return;
      }
      const r = await syncHealth(source, user.user_id);
      setResult(r);
      if (r.twin_version) await refresh();
      await state.refetch();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'The import did not finish. Try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page intro="Let your twin fill in by itself from the health app already on your phone.">
      <Card>
        <Txt variant="heading">What is read</Txt>
        <Txt variant="bodySmall">Steps, sleep, exercise and weight, for up to the last 30 days. Nothing else.</Txt>
        <Txt variant="bodySmall">
          Your phone asks you first, and you choose each kind. We only read: nothing is written to your health app. The
          records are stored in your HumanTwin account.
        </Txt>
        <Txt variant="bodySmall">
          A watch that saves to your phone’s health app is included. What you typed yourself always counts first.
        </Txt>
      </Card>
      {state.isLoading ? <Txt variant="bodySmall">Loading…</Txt> : null}
      {s && (!source || s.status === 'unsupported') ? (
        <Notice tone="warn">
          This needs the installed HumanTwin app on an Android phone or an iPhone. It does not work in the web version
          or in Expo Go.
        </Notice>
      ) : null}
      {s?.status === 'missing' ? (
        <Notice tone="warn">Install or update Health Connect from the Play Store, then come back here.</Notice>
      ) : null}
      {source && s?.status === 'ready' ? (
        <Card testID="health-choice">
          <Txt variant="heading">{source.name}</Txt>
          <Txt variant="bodySmall">
            {s.on
              ? `On. Last import: ${s.lastSync ? new Date(s.lastSync).toLocaleString() : 'not yet'}. It runs when you open the app, at most once an hour.`
              : 'Off.'}
          </Txt>
          {result ? <Notice>{describeImport(result)}</Notice> : null}
          <FormError message={error} />
          <Button
            testID="health-run"
            title={s.on ? 'Import now' : `Connect ${source.name}`}
            busy={busy}
            onPress={() => void run(!s.on)}
          />
          {s.on ? (
            <Button
              testID="health-off"
              title="Stop importing"
              kind="quiet"
              onPress={async () => {
                await saveHealth(user!.user_id, { on: false, lastSync: s.lastSync });
                setResult(null);
                await state.refetch();
              }}
            />
          ) : null}
          <Txt variant="caption">{source.settingsHint} Records already imported stay until you delete them.</Txt>
        </Card>
      ) : null}
    </Page>
  );
}
