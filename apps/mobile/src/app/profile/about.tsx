import type { Profile } from '@humantwin/api-client';
import { useState } from 'react';

import { Button, FormError, SavedNote } from '@/components/form';
import { AboutForm, aboutFromProfile, aboutToBody, type AboutDraft, type AboutErrors } from '@/components/profile';
import { Page, Txt } from '@/components/ui';
import { useProfile, useSaveProfile } from '@/lib/queries';

export default function AboutScreen() {
  const profile = useProfile();
  return profile.data ? <AboutEditor saved={profile.data} /> : <Page intro="Loading…" />;
}

function AboutEditor({ saved }: { saved: Profile }) {
  const save = useSaveProfile();
  const [draft, setDraft] = useState<AboutDraft>(() => aboutFromProfile(saved));
  const [errors, setErrors] = useState<AboutErrors>({});
  const [version, setVersion] = useState<number | null | undefined>(undefined);

  const submit = async () => {
    const { body, errors: e } = aboutToBody(draft);
    setErrors(e);
    if (Object.keys(e).length) return;
    const saved = await save.mutateAsync(body).catch(() => null);
    if (saved) setVersion(saved.twin_version);
  };

  return (
    <Page intro="Empty fields stay unknown. A weight you enter is saved as a new measurement.">
      {saved.weight ? (
        <Txt variant="caption">
          Last weight {saved.weight.value_kg} kg on {new Date(saved.weight.measured_at).toLocaleDateString()}
        </Txt>
      ) : null}
      <AboutForm
        value={draft}
        onChange={(d) => {
          setDraft(d);
          setVersion(undefined);
        }}
        errors={errors}
      />
      <FormError message={save.error?.message} />
      <Button testID="save" title="Save" onPress={submit} busy={save.isPending} />
      <SavedNote version={version} />
    </Page>
  );
}
