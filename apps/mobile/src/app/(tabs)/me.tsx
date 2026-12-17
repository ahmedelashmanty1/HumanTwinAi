import { Link } from 'expo-router';
import { Pressable } from 'react-native';

import { ComingSoon, Screen, Txt } from '@/components/ui';
import { colors, minTouch } from '@/theme/tokens';

export default function MeScreen() {
  return (
    <Screen title="Me" subtitle="Profile, allergies, medicines, goals and twin history.">
      <ComingSoon what="Profile, medications and twin history" increment="Increment 1" />
      <Link href="/connection" asChild>
        <Pressable accessibilityRole="link" style={{ minHeight: minTouch, justifyContent: 'center' }}>
          <Txt variant="body" style={{ color: colors.twin }}>
            Connection status →
          </Txt>
        </Pressable>
      </Link>
    </Screen>
  );
}
