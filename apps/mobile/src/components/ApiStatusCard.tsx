import type { Health } from '@humantwin/api-client';
import { CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react-native';
import { Pressable, StyleSheet, View } from 'react-native';

import { Card, Txt } from '@/components/ui';
import { apiBaseUrl } from '@/lib/api';
import { colors, minTouch, radius, space } from '@/theme/tokens';

const SERVICE_LABEL: Record<string, string> = {
  database: 'Database',
  redis: 'Job queue',
  storage: 'Photo storage',
  kg: 'Knowledge graph',
};

type Props = {
  health?: Health;
  isLoading: boolean;
  isError: boolean;
  onRetry: () => void;
  detailed?: boolean;
};

/** Shows whether the phone reaches the API. Every state has an icon AND a word (colour is never the only signal). */
export function ApiStatusCard({ health, isLoading, isError, onRetry, detailed = false }: Props) {
  if (isLoading) {
    return (
      <Card accessibilityLabel="Checking the API connection">
        <Row icon={<LoaderCircle color={colors.inkSoft} size={22} />} label="Checking the API…" />
      </Card>
    );
  }
  if (isError || !health) {
    return (
      <Card style={styles.warn} accessibilityLabel="API not reachable">
        <Row icon={<CircleAlert color={colors.safety} size={22} />} label="API not reachable" />
        <Txt variant="bodySmall">
          Tried {apiBaseUrl}. Check that the backend is running (docker compose up) and that the phone is on the same
          Wi-Fi as the computer.
        </Txt>
        <Pressable accessibilityRole="button" onPress={onRetry} style={styles.button}>
          <Txt variant="body" style={styles.buttonText}>
            Try again
          </Txt>
        </Pressable>
      </Card>
    );
  }
  const allUp = health.status === 'ok';
  const kg = health.services.kg?.detail as { counts?: Record<string, number> } | undefined;
  return (
    <Card accessibilityLabel={allUp ? 'API connected, all services up' : 'API connected, some services down'}>
      <Row
        icon={allUp ? <CircleCheck color={colors.twin} size={22} /> : <CircleAlert color={colors.safety} size={22} />}
        label={allUp ? 'API connected' : 'API connected, some services down'}
      />
      <Txt variant="caption">
        {apiBaseUrl} · version {health.version}
      </Txt>
      {detailed ? (
        <View style={styles.list}>
          {Object.entries(health.services).map(([name, s]) => (
            <View key={name} style={styles.serviceRow}>
              <Txt variant="bodySmall">{SERVICE_LABEL[name] ?? name}</Txt>
              <Txt variant="caption" style={{ color: s.status === 'up' ? colors.twin : colors.safety }}>
                {s.status === 'up' ? '● up' : '▲ down'}
              </Txt>
            </View>
          ))}
          {kg?.counts ? (
            <Txt variant="caption" testID="kg-counts">
              Graph: {kg.counts.foods?.toLocaleString('en')} foods · {kg.counts.drugs?.toLocaleString('en')} drugs ·{' '}
              {kg.counts.studies?.toLocaleString('en')} studies · {kg.counts.products} products ·{' '}
              {kg.counts.allergen_links} allergen links
            </Txt>
          ) : null}
        </View>
      ) : null}
    </Card>
  );
}

function Row({ icon, label }: { icon: React.ReactNode; label: string }) {
  return (
    <View style={styles.row}>
      {icon}
      <Txt variant="heading">{label}</Txt>
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  warn: { backgroundColor: colors.safetySoft },
  list: { marginTop: space.sm, gap: space.xs },
  serviceRow: { flexDirection: 'row', justifyContent: 'space-between', minHeight: 28, alignItems: 'center' },
  button: {
    minHeight: minTouch,
    borderRadius: radius.button,
    backgroundColor: colors.twin,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: space.sm,
  },
  buttonText: { color: colors.surface },
});
