import type { DeclaredList, Profile } from '@humantwin/api-client';
import { useState } from 'react';

import { Button, FormError, SavedNote } from '@/components/form';
import { DeclaredEditor } from '@/components/profile';
import { Page } from '@/components/ui';
import { useProfile, useSaveProfile } from '@/lib/queries';

export default function ConditionsScreen() {
  const profile = useProfile();
  return profile.data ? <ConditionsEditor saved={profile.data} /> : <Page intro="Loading…" />;
}

function ConditionsEditor({ saved }: { saved: Profile }) {
  const save = useSaveProfile();
  const [value, setValue] = useState<DeclaredList>(() => ({
    declared: saved.conditions_declared,
    items: saved.conditions.map((c) => c.name),
  }));
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  return (
    <Page intro="Conditions you have been told about by a doctor. HumanTwin does not diagnose.">
      <DeclaredEditor
        kind="conditions"
        value={value}
        onChange={(v) => {
          setValue(v);
          setVersion(undefined);
        }}
      />
      <FormError message={save.error?.message} />
      <Button
        testID="save"
        title="Save conditions"
        busy={save.isPending}
        onPress={async () => {
          const saved = await save.mutateAsync({ conditions: value }).catch(() => null);
          if (saved) setVersion(saved.twin_version);
        }}
      />
      <SavedNote version={version} />
    </Page>
  );
}
