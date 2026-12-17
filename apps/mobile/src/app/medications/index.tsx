import { useRouter } from 'expo-router';
import { Pressable, View } from 'react-native';

import { Button } from '@/components/form';
import { statusPill } from '@/components/medication';
import { Card, Page, Txt } from '@/components/ui';
import { useMedications } from '@/lib/queries';

export default function MedicationsScreen() {
  const router = useRouter();
  const meds = useMedications();
  return (
    <Page intro="Medicines are matched to the exact product so food checks use its own label. Doses are never changed.">
      {meds.isLoading ? <Txt variant="bodySmall">Loading…</Txt> : null}
      {meds.data?.length === 0 ? <Txt variant="body">No medicines recorded.</Txt> : null}
      {meds.data?.map((m) => (
        <Pressable
          key={m.medication_id}
          accessibilityRole="button"
          onPress={() => router.push({ pathname: '/medications/[id]', params: { id: m.medication_id } })}>
          <Card>
            <Txt variant="heading">{m.product?.title ?? m.name}</Txt>
            <View style={{ gap: 4 }}>
              {statusPill(m.matching_status)}
              <Txt variant="caption">
                {[m.strength, m.schedule, m.active ? null : `ended ${m.end_date}`].filter(Boolean).join(' · ') || ' '}
              </Txt>
            </View>
          </Card>
        </Pressable>
      ))}
      <Button testID="add-med" title="Add a medicine" onPress={() => router.push('/medications/add')} />
    </Page>
  );
}
