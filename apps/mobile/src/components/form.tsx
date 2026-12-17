/** Form building blocks: buttons, fields, chips, rows and notices (docs/plan/08_UX_UI_GUIDELINES.md). */
import { ChevronRight, X } from 'lucide-react-native';
import { useState, type ReactNode } from 'react';
import { ActivityIndicator, Pressable, StyleSheet, TextInput, View, type TextInputProps } from 'react-native';

import { Txt } from '@/components/ui';
import { colors, fonts, minTouch, radius, space } from '@/theme/tokens';

export function Button({
  title,
  onPress,
  kind = 'primary',
  busy = false,
  disabled = false,
  testID,
}: {
  title: string;
  onPress: () => void;
  kind?: 'primary' | 'secondary' | 'quiet';
  busy?: boolean;
  disabled?: boolean;
  testID?: string;
}) {
  const off = disabled || busy;
  return (
    <Pressable
      testID={testID}
      accessibilityRole="button"
      accessibilityState={{ disabled: off, busy }}
      onPress={off ? undefined : onPress}
      style={({ pressed }) => [
        styles.button,
        kind === 'primary' && styles.primary,
        kind === 'secondary' && styles.secondary,
        kind === 'quiet' && styles.quiet,
        off && styles.off,
        pressed && !off && styles.pressed,
      ]}>
      {busy ? (
        <ActivityIndicator color={kind === 'primary' ? colors.surface : colors.twin} />
      ) : (
        <Txt variant="body" style={[styles.buttonText, { color: kind === 'primary' ? colors.surface : colors.twin }]}>
          {title}
        </Txt>
      )}
    </Pressable>
  );
}

export function Field({
  label,
  hint,
  error,
  ...input
}: TextInputProps & { label: string; hint?: string; error?: string | null }) {
  return (
    <View style={styles.field}>
      <Txt variant="caption" style={styles.label}>
        {label}
      </Txt>
      <TextInput
        accessibilityLabel={label}
        placeholderTextColor={colors.grey}
        {...input}
        style={[styles.input, error ? styles.inputError : null]}
      />
      {error ? (
        <Txt variant="caption" style={styles.error} accessibilityLiveRegion="polite">
          {error}
        </Txt>
      ) : hint ? (
        <Txt variant="caption">{hint}</Txt>
      ) : null}
    </View>
  );
}

/** Pick one of several options. Selecting the current option again clears it (back to unknown) if allowed. */
export function Choice<T extends string>({
  label,
  options,
  value,
  onChange,
  clearable = false,
}: {
  label?: string;
  options: { value: T; label: string }[];
  value: T | null | undefined;
  onChange: (value: T | null) => void;
  clearable?: boolean;
}) {
  return (
    <View style={styles.field}>
      {label ? (
        <Txt variant="caption" style={styles.label}>
          {label}
        </Txt>
      ) : null}
      <View style={styles.chips} accessibilityRole="radiogroup">
        {options.map((o) => {
          const on = value === o.value;
          return (
            <Pressable
              key={o.value}
              accessibilityRole="radio"
              accessibilityState={{ checked: on }}
              onPress={() => onChange(on && clearable ? null : o.value)}
              style={[styles.chip, on && styles.chipOn]}>
              <Txt variant="bodySmall" style={on ? styles.chipTextOn : styles.chipText}>
                {o.label}
              </Txt>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/** Free-text list: type and add, tap × to remove. `describe` can annotate each item (e.g. allergy group). */
export function ChipInput({
  label,
  items,
  onChange,
  placeholder,
  describe,
  testID,
}: {
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
  placeholder?: string;
  describe?: (item: string) => { text: string; warn?: boolean } | null;
  testID?: string;
}) {
  const [draft, setDraft] = useState('');
  const add = () => {
    const value = draft.trim();
    if (value && !items.some((x) => x.toLowerCase() === value.toLowerCase())) onChange([...items, value]);
    setDraft('');
  };
  return (
    <View style={styles.field}>
      <Txt variant="caption" style={styles.label}>
        {label}
      </Txt>
      <View style={styles.addRow}>
        <TextInput
          testID={testID}
          accessibilityLabel={label}
          value={draft}
          onChangeText={setDraft}
          onSubmitEditing={add}
          placeholder={placeholder}
          placeholderTextColor={colors.grey}
          returnKeyType="done"
          style={[styles.input, { flex: 1 }]}
        />
        <Button title="Add" kind="secondary" onPress={add} disabled={!draft.trim()} />
      </View>
      <View style={{ gap: space.xs }}>
        {items.map((item) => {
          const note = describe?.(item);
          return (
            <View key={item} style={styles.itemRow}>
              <View style={{ flex: 1 }}>
                <Txt variant="body">{item}</Txt>
                {note ? (
                  <Txt variant="caption" style={note.warn ? { color: colors.safety } : undefined}>
                    {note.text}
                  </Txt>
                ) : null}
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel={`Remove ${item}`}
                onPress={() => onChange(items.filter((x) => x !== item))}
                style={styles.remove}>
                <X color={colors.inkSoft} size={18} />
              </Pressable>
            </View>
          );
        })}
      </View>
    </View>
  );
}

export function Row({
  title,
  detail,
  onPress,
  testID,
}: {
  title: string;
  detail?: string | null;
  onPress: () => void;
  testID?: string;
}) {
  return (
    <Pressable testID={testID} accessibilityRole="button" onPress={onPress} style={styles.row}>
      <View style={{ flex: 1, gap: 2 }}>
        <Txt variant="body">{title}</Txt>
        {detail ? <Txt variant="caption">{detail}</Txt> : null}
      </View>
      <ChevronRight color={colors.inkSoft} size={20} />
    </Pressable>
  );
}

/** A status chip. `tone` follows the palette: teal for the twin/OK, apricot for unresolved, grey for unknown. */
export function Pill({ text, tone = 'neutral' }: { text: string; tone?: 'ok' | 'warn' | 'neutral' }) {
  const bg = tone === 'ok' ? colors.surfaceAlt : tone === 'warn' ? colors.safetySoft : colors.bg;
  const fg = tone === 'ok' ? colors.twin : tone === 'warn' ? colors.safety : colors.inkSoft;
  return (
    <View style={[styles.pill, { backgroundColor: bg }]}>
      <Txt variant="caption" style={{ color: fg, fontFamily: fonts.bodySemi }}>
        {text}
      </Txt>
    </View>
  );
}

export function Notice({ children, tone = 'info' }: { children: ReactNode; tone?: 'info' | 'warn' }) {
  return (
    <View style={[styles.notice, tone === 'warn' && { backgroundColor: colors.safetySoft }]}>
      {typeof children === 'string' ? <Txt variant="bodySmall">{children}</Txt> : children}
    </View>
  );
}

export function FormError({ message }: { message?: string | null }) {
  if (!message) return null;
  return (
    <Txt variant="bodySmall" style={styles.error} accessibilityLiveRegion="polite" accessibilityRole="alert">
      {message}
    </Txt>
  );
}

/** After a save: which twin version it created, or that nothing changed (a replay makes no version). */
export function SavedNote({ version }: { version: number | null | undefined }) {
  if (version === undefined) return null;
  return (
    <Txt variant="bodySmall" testID="saved-note" accessibilityLiveRegion="polite" style={{ color: colors.twin }}>
      {version === null ? 'Saved. Nothing changed, so no new twin version.' : `Saved. Twin version ${version} created.`}
    </Txt>
  );
}

/** Parse a decimal typed by the user ("70,5" or "70.5"). Empty stays undefined: unknown, never zero. */
export function parseNumber(text: string): number | undefined {
  const t = text.trim().replace(',', '.');
  if (!t) return undefined;
  const n = Number(t);
  return Number.isFinite(n) ? n : NaN;
}

/** Accepts YYYY-MM-DD; empty stays undefined. */
export function parseDate(text: string): string | undefined | null {
  const t = text.trim();
  if (!t) return undefined;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(t)) return null;
  const d = new Date(`${t}T00:00:00Z`);
  return Number.isNaN(d.getTime()) || d.toISOString().slice(0, 10) !== t ? null : t;
}

const styles = StyleSheet.create({
  button: {
    minHeight: minTouch,
    paddingHorizontal: space.md,
    borderRadius: radius.button,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primary: { backgroundColor: colors.twin },
  secondary: { backgroundColor: colors.surfaceAlt },
  quiet: { backgroundColor: 'transparent' },
  off: { opacity: 0.5 },
  pressed: { opacity: 0.8 },
  buttonText: { fontFamily: fonts.bodySemi },
  field: { gap: space.xs },
  label: { color: colors.ink, fontFamily: fonts.bodySemi },
  input: {
    minHeight: minTouch,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.button,
    paddingHorizontal: space.md,
    backgroundColor: colors.surface,
    fontFamily: fonts.body,
    fontSize: 17,
    color: colors.ink,
  },
  inputError: { borderColor: colors.safety },
  error: { color: colors.safety },
  chips: { flexDirection: 'row', flexWrap: 'wrap', gap: space.sm },
  chip: {
    minHeight: minTouch,
    paddingHorizontal: space.md,
    borderRadius: radius.chip,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    justifyContent: 'center',
  },
  chipOn: { backgroundColor: colors.twin, borderColor: colors.twin },
  chipText: { color: colors.ink },
  chipTextOn: { color: colors.surface, fontFamily: fonts.bodySemi },
  addRow: { flexDirection: 'row', gap: space.sm, alignItems: 'center' },
  itemRow: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: colors.bg,
    borderRadius: radius.button,
    paddingLeft: space.md,
    minHeight: minTouch,
  },
  remove: { width: minTouch, height: minTouch, alignItems: 'center', justifyContent: 'center' },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    minHeight: 56,
    paddingVertical: space.sm,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
    gap: space.sm,
  },
  pill: { alignSelf: 'flex-start', paddingHorizontal: space.sm, paddingVertical: 2, borderRadius: radius.chip },
  notice: { backgroundColor: colors.surfaceAlt, borderRadius: radius.button, padding: space.md, gap: space.xs },
});
