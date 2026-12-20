import type { DeclaredList, Profile } from '@humantwin/api-client';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, FormError, Pill, SavedNote } from '@/components/form';
import { Conflicts, DeclaredEditor } from '@/components/profile';
import { Card, Page, Txt } from '@/components/ui';
import { useProfile, useSaveProfile } from '@/lib/queries';
import { space } from '@/theme/tokens';

export default function AllergiesScreen() {
  const profile = useProfile();
  return profile.data ? <AllergiesEditor saved={profile.data} /> : <Page intro="Loading…" />;
}

function AllergiesEditor({ saved }: { saved: Profile }) {
  const save = useSaveProfile();
  const [value, setValue] = useState<DeclaredList>(() => ({
    declared: saved.allergies_declared,
    items: saved.allergies.map((a) => a.allergen),
  }));
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  return (
    <Page>
      <Conflicts profile={saved} />
      <Card testID="allergy-status">
        <Txt variant="heading">Saved now</Txt>
        {saved.allergies_declared === 'unknown' ? <Pill text="Unknown: not answered yet" tone="warn" /> : null}
        {saved.allergies_declared === 'none' ? <Pill text="None: no known allergies" tone="ok" /> : null}
        {saved.allergies.map((a) => (
          <View key={a.allergy_id} style={{ gap: 2 }}>
            <Txt variant="body">{a.allergen}</Txt>
            {a.checkable ? (
              <Pill text={`Checked as ${a.kg_group_name}`} tone="ok" />
            ) : (
              <Pill text="Cannot be checked (outside the 9 groups)" tone="warn" />
            )}
          </View>
        ))}
      </Card>
      <View style={{ gap: space.md }}>
        <DeclaredEditor
          kind="allergies"
          value={value}
          onChange={(v) => {
            setValue(v);
            setVersion(undefined);
          }}
        />
        <FormError message={save.error?.message} />
        <Button
          testID="save"
          title="Save allergies"
          busy={save.isPending}
          onPress={async () => {
            const saved = await save.mutateAsync({ allergies: value }).catch(() => null);
            if (saved) setVersion(saved.twin_version);
          }}
        />
        <SavedNote version={version} />
      </View>
    </Page>
  );
}
