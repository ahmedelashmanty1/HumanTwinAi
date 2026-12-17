import type { ReactNode } from 'react';
import { ScrollView, StyleSheet, Text, View, type TextProps, type ViewProps } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { colors, radius, shadow, space, type } from '@/theme/tokens';

type Variant = keyof typeof type;

export function Txt({ variant = 'body', style, ...rest }: TextProps & { variant?: Variant }) {
  return <Text {...rest} style={[type[variant], style]} />;
}

export function Screen({ title, subtitle, children }: { title: string; subtitle?: string; children?: ReactNode }) {
  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView contentContainerStyle={styles.scroll} keyboardShouldPersistTaps="handled">
        <Txt variant="caption" style={styles.wordmark} accessibilityRole="text">
          HumanTwin AI
        </Txt>
        <Txt variant="title" accessibilityRole="header">
          {title}
        </Txt>
        {subtitle ? <Txt variant="bodySmall">{subtitle}</Txt> : null}
        <View style={styles.body}>{children}</View>
      </ScrollView>
    </SafeAreaView>
  );
}

/** A pushed screen under a navigation header: no wordmark or big title, just scrolling content. */
export function Page({ intro, children }: { intro?: string; children?: ReactNode }) {
  return (
    <ScrollView
      style={styles.safe}
      contentContainerStyle={[styles.scroll, { gap: space.md }]}
      keyboardShouldPersistTaps="handled">
      {intro ? <Txt variant="bodySmall">{intro}</Txt> : null}
      {children}
    </ScrollView>
  );
}

export function Card({ style, children, ...rest }: ViewProps) {
  return (
    <View {...rest} style={[styles.card, style]}>
      {children}
    </View>
  );
}

/** Placeholder for a screen that later increments build. Says what will come, not invented content. */
export function ComingSoon({ what, increment }: { what: string; increment: string }) {
  return (
    <Card style={styles.dashed}>
      <Txt variant="heading">{what}</Txt>
      <Txt variant="bodySmall">Arrives in {increment}.</Txt>
    </Card>
  );
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colors.bg },
  scroll: { padding: space.md, paddingBottom: space.xxl, gap: space.xs },
  wordmark: { color: colors.twin, letterSpacing: 1, textTransform: 'uppercase' },
  body: { marginTop: space.md, gap: space.md },
  card: { backgroundColor: colors.surface, borderRadius: radius.card, padding: space.md, gap: space.sm, ...shadow },
  dashed: { borderWidth: 1.5, borderStyle: 'dashed', borderColor: colors.twin, shadowOpacity: 0, elevation: 0 },
});
