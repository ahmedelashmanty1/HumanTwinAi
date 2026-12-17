import { FormError } from '@/components/form';
import { VersionCard } from '@/components/twin';
import { Page, Txt } from '@/components/ui';
import { useTwinVersions } from '@/lib/queries';

export default function TwinHistoryScreen() {
  const versions = useTwinVersions();
  return (
    <Page intro="Every change you confirm makes a new version. Older versions never change, so you can see what any check was based on.">
      {versions.isLoading ? <Txt variant="bodySmall">Loading…</Txt> : null}
      <FormError message={versions.error?.message} />
      {versions.data?.length === 0 ? (
        <Txt variant="body">No versions yet. Save your profile to create version 1.</Txt>
      ) : null}
      {versions.data?.map((v, i) => (
        <VersionCard key={v.version} version={v} current={i === 0} />
      ))}
    </Page>
  );
}
