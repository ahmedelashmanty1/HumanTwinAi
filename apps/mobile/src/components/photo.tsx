/**
 * Meal-by-photo review (INC-03 task 6): each predicted food with keep/remove, the FDC record it maps to, grams marked
 * "estimate", and allergy prompts in apricot. Predictions are labelled as predictions until the user confirms.
 */
import type { FoodHit, PhotoAnalysis } from '@humantwin/api-client';
import { Image } from 'expo-image';
import { Pressable, StyleSheet, View } from 'react-native';

import { Pill } from '@/components/form';
import { FoodSearch, ItemRow } from '@/components/meal';
import { Txt } from '@/components/ui';
import { shortName } from '@/lib/meals';
import { chooseOption, gramsLabel, setAccepted, type ReviewItem } from '@/lib/photo';
import { colors, fonts, minTouch, radius, space } from '@/theme/tokens';

export function PhotoPreview({ uri }: { uri: string | null | undefined }) {
  if (!uri) return null;
  return (
    <Image
      source={{ uri }}
      style={styles.photo}
      contentFit="cover"
      accessibilityLabel="Your meal photo"
      testID="meal-photo"
    />
  );
}

/** Model identity on every analysis (NFR11) and the plain-words uncertainty note. */
export function ModelNote({ analysis }: { analysis: PhotoAnalysis }) {
  const secs = analysis.latency_ms ? ` in ${(analysis.latency_ms / 1000).toFixed(1)} s` : '';
  return (
    <View style={{ gap: space.xs }}>
      <Txt variant="caption" testID="model-note">
        Suggested by {analysis.model_id ?? 'the photo model'}
        {analysis.analyzer ? ` (${analysis.analyzer})` : ''}
        {secs}.
      </Txt>
      <Txt variant="caption">{analysis.uncertainty_note}</Txt>
    </View>
  );
}

function toggleStyle(on: boolean) {
  return [styles.toggle, on && styles.toggleOn];
}

export function CandidateCard({ item, onChange }: { item: ReviewItem; onChange: (item: ReviewItem) => void }) {
  const label = gramsLabel(item);
  const pick = (h: FoodHit) =>
    onChange(
      chooseOption(item, {
        food_id: h.food_id,
        fdc_id: h.fdc_id,
        name: h.name,
        match: h.match,
        energy_kcal_per_100g: h.energy_kcal_per_100g,
      }),
    );
  return (
    <View
      style={[styles.card, !item.accepted && styles.cardOff]}
      testID={`candidate-${item.candidateIndex}`}
      accessibilityLabel={`Predicted ${item.predictedName}`}>
      <View style={styles.head}>
        <View style={{ flex: 1, gap: 2 }}>
          <Txt variant="caption">Predicted</Txt>
          <Txt variant="body" style={{ fontFamily: fonts.bodySemi }}>
            {item.predictedName}
          </Txt>
        </View>
        <View style={styles.toggles} accessibilityRole="radiogroup">
          <Pressable
            testID={`keep-${item.candidateIndex}`}
            accessibilityRole="radio"
            accessibilityState={{ checked: item.accepted, disabled: !item.draft }}
            onPress={() => onChange(setAccepted(item, true))}
            style={toggleStyle(item.accepted)}>
            <Txt variant="caption" style={item.accepted ? styles.toggleTextOn : undefined}>
              Keep
            </Txt>
          </Pressable>
          <Pressable
            testID={`remove-${item.candidateIndex}`}
            accessibilityRole="radio"
            accessibilityState={{ checked: !item.accepted }}
            onPress={() => onChange(setAccepted(item, false))}
            style={toggleStyle(!item.accepted)}>
            <Txt variant="caption" style={!item.accepted ? styles.toggleTextOn : undefined}>
              Remove
            </Txt>
          </Pressable>
        </View>
      </View>

      {item.flags.length ? (
        <View style={styles.allergy} testID={`allergy-${item.candidateIndex}`} accessibilityRole="alert">
          <Txt variant="bodySmall" style={{ color: colors.ink }}>
            May contain {item.flags.map((f) => f.allergen).join(', ')}
            {item.flags.some((f) => f.via.toLowerCase() !== item.predictedName.toLowerCase())
              ? ` (${item.flags.map((f) => f.via).join(', ')})`
              : ''}
            . Please confirm what is really in your meal.
          </Txt>
        </View>
      ) : null}

      {item.draft ? (
        item.accepted ? (
          <ItemRow
            item={item.draft}
            index={item.candidateIndex}
            onChange={(d) => onChange({ ...item, draft: d })}
            onRemove={() => onChange(setAccepted(item, false))}
            removeLabel={`Remove ${item.predictedName}`}>
            <Txt variant="caption">
              FoodData Central {item.draft.fdc_id}
              {item.match === 'fdc_id' || item.match === 'alias' ? ` · ${item.match} match` : ' · chosen by you'}
            </Txt>
            {label ? <Pill text={label} tone="warn" /> : null}
          </ItemRow>
        ) : (
          <Txt variant="caption">Removed: {shortName(item.draft.name)} will not be saved.</Txt>
        )
      ) : (
        <View style={{ gap: space.xs }}>
          <Txt variant="bodySmall" testID={`nomatch-${item.candidateIndex}`}>
            {item.match === 'name'
              ? 'Pick the food that matches (they differ in nutrients, e.g. cooked or dry), or search:'
              : item.match === 'similar'
                ? 'Only similar names were found. Pick the right food, or search:'
                : 'No FoodData Central match. Search for the food, or remove it.'}
          </Txt>
          {item.options.map((o) => (
            <Pressable
              key={o.food_id}
              accessibilityRole="button"
              onPress={() => onChange(chooseOption(item, o))}
              style={styles.option}>
              <Txt variant="bodySmall" style={{ color: colors.ink }}>
                {o.name}
              </Txt>
              <Txt variant="caption">
                FDC {o.fdc_id} · {o.match === 'similar' ? 'similar name' : 'name match'}
              </Txt>
            </Pressable>
          ))}
          <FoodSearch onPick={pick} />
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  photo: { width: '100%', aspectRatio: 4 / 3, borderRadius: radius.card, backgroundColor: colors.surfaceAlt },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radius.card,
    padding: space.sm,
    gap: space.sm,
    borderWidth: 1,
    borderColor: colors.border,
  },
  cardOff: { opacity: 0.6 },
  head: { flexDirection: 'row', alignItems: 'center', gap: space.sm },
  toggles: { flexDirection: 'row', gap: space.xs },
  toggle: {
    minHeight: minTouch,
    minWidth: 64,
    paddingHorizontal: space.sm,
    borderRadius: radius.chip,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  toggleOn: { backgroundColor: colors.twin, borderColor: colors.twin },
  toggleTextOn: { color: colors.surface, fontFamily: fonts.bodySemi },
  allergy: { backgroundColor: colors.safetySoft, borderRadius: radius.button, padding: space.sm },
  option: {
    minHeight: minTouch,
    justifyContent: 'center',
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
  },
});
