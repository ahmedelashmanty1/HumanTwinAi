import { Link } from 'expo-router';
import { Pressable } from 'react-native';

import { ApiStatusCard } from '@/components/ApiStatusCard';
import { ComingSoon, Screen, Txt } from '@/components/ui';
import { useHealth } from '@/lib/api';
import { colors, minTouch } from '@/theme/tokens';

export default function TodayScreen() {
  const health = useHealth();
  return (
    <Screen title="Today" subtitle="Your twin, today's totals and your next meal.">
      <ApiStatusCard
        health={health.data}
        isLoading={health.isLoading}
        isError={health.isError}
        onRetry={() => health.refetch()}
      />
      <Link href="/connection" asChild>
        <Pressable accessibilityRole="link" style={{ minHeight: minTouch, justifyContent: 'center' }}>
          <Txt variant="body" style={{ color: colors.twin }}>
            See service details →
          </Txt>
        </Pressable>
      </Link>
      <ComingSoon what="Twin summary and quick add" increment="Increments 1 and 2" />
    </Screen>
  );
}
