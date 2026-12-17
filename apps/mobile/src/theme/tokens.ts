/**
 * Design tokens: palette "Clinical Teal" and type scale (docs/plan/08_UX_UI_GUIDELINES.md).
 * Light mode only for the MVP.
 */
export const colors = {
  bg: '#F4F8FA', // Mist: app background
  surface: '#FFFFFF', // cards
  surfaceAlt: '#E2F0F3', // Ice: secondary surfaces, chips
  ink: '#0B3A47', // Deep Ocean: headlines, primary text
  inkSoft: '#5E7F89', // secondary text
  twin: '#14A3A0', // Twin Teal: the twin, AI, primary actions
  food: '#7DC57A', // Fresh Green: food and nutrition accents
  safety: '#E9805C', // Apricot: safety only (blocked, warnings)
  safetySoft: '#FCE6D8', // Peach: background of warnings
  grey: '#8A9BA1',
  border: '#D5E4E8',
} as const;

export const fonts = {
  headline: 'Sora_600SemiBold',
  headlineBold: 'Sora_700Bold',
  number: 'Sora_600SemiBold',
  body: 'Inter_400Regular',
  bodyMedium: 'Inter_500Medium',
  bodySemi: 'Inter_600SemiBold',
} as const;

/** Scale: 32 / 24 / 20 / 17 (body) / 15 / 13 (caption). Minimum body 15 on phones. */
export const type = {
  display: { fontFamily: fonts.headlineBold, fontSize: 32, lineHeight: 40, color: colors.ink },
  title: { fontFamily: fonts.headline, fontSize: 24, lineHeight: 31, color: colors.ink },
  heading: { fontFamily: fonts.headline, fontSize: 20, lineHeight: 26, color: colors.ink },
  body: { fontFamily: fonts.body, fontSize: 17, lineHeight: 24, color: colors.ink },
  bodySmall: { fontFamily: fonts.body, fontSize: 15, lineHeight: 21, color: colors.inkSoft },
  caption: { fontFamily: fonts.bodyMedium, fontSize: 13, lineHeight: 18, color: colors.inkSoft },
  number: { fontFamily: fonts.number, fontSize: 24, lineHeight: 30, color: colors.ink },
} as const;

/** 8-pt grid. */
export const space = { xs: 4, sm: 8, md: 16, lg: 24, xl: 32, xxl: 48 } as const;
export const radius = { card: 16, chip: 999, button: 14 } as const;
export const minTouch = 44;

export const shadow = {
  shadowColor: '#0B3A47',
  shadowOpacity: 0.08,
  shadowRadius: 16,
  shadowOffset: { width: 0, height: 6 },
  elevation: 3,
} as const;
