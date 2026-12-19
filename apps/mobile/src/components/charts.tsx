/**
 * Two small single-series charts for Progress. A day without a record is a gap with a dash, never a zero bar. Tapping a
 * point or a bar shows its exact value; the screen also lists the values as text.
 */
import { useState } from 'react';
import { Pressable, StyleSheet, View, type LayoutChangeEvent } from 'react-native';
import Svg, { Circle, Line, Path, Rect, Text as SvgText } from 'react-native-svg';

import { Txt } from '@/components/ui';
import { colors, fonts, space } from '@/theme/tokens';

const shortDay = (iso: string) =>
  new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });

function useWidth(): [number, (e: LayoutChangeEvent) => void] {
  const [w, setW] = useState(320);
  return [w, (e) => setW(Math.round(e.nativeEvent.layout.width))];
}

export type Point = { id: string; at: string; day: string; value: number };

/** The scale never starts at zero for weight, so both ends are labelled. `goal` is the user's own target. */
export function weightScale(values: number[], goal: number | null): [number, number] {
  const all = goal === null ? values : [...values, goal];
  const [lo, hi] = [Math.min(...all), Math.max(...all)];
  const pad = Math.max(1, (hi - lo) * 0.15);
  return [Math.floor(lo - pad), Math.ceil(hi + pad)];
}

export function WeightChart({ points, goal }: { points: Point[]; goal: number | null }) {
  const [width, onLayout] = useWidth();
  const [picked, setPicked] = useState<string | null>(null);
  const height = 170;
  const box = { l: 36, r: 12, t: 12, b: 24 };
  const [lo, hi] = weightScale(points.map((p) => p.value), goal); // prettier-ignore
  const times = points.map((p) => new Date(p.at).getTime());
  const [t0, t1] = [Math.min(...times), Math.max(...times)];
  const x = (t: number) => (t1 === t0 ? width / 2 : box.l + ((t - t0) / (t1 - t0)) * (width - box.l - box.r));
  const y = (v: number) => box.t + ((hi - v) / (hi - lo)) * (height - box.t - box.b);
  const shown = points.find((p) => p.id === picked) ?? points[points.length - 1];
  const path = points.map((p, i) => `${i ? 'L' : 'M'}${x(times[i])},${y(p.value)}`).join(' ');
  return (
    <View onLayout={onLayout} testID="weight-chart">
      <Txt variant="bodySmall" style={styles.readout} accessibilityLiveRegion="polite">
        {shown.value} kg · {shortDay(shown.day)}
      </Txt>
      <View>
        <Svg
          width={width}
          height={height}
          accessibilityLabel={`Weight, ${points.length} measurements from ${points[0].value} to ${points[points.length - 1].value} kg`}>
          {[lo, hi].map((v) => (
            <Line key={v} x1={box.l} x2={width - box.r} y1={y(v)} y2={y(v)} stroke={colors.border} strokeWidth={1} />
          ))}
          {[lo, hi].map((v) => (
            <SvgText
              key={v}
              x={box.l - 6}
              y={y(v) + 4}
              fontSize={12}
              textAnchor="end"
              fill={colors.inkSoft}
              fontFamily={fonts.body}>
              {v}
            </SvgText>
          ))}
          {goal !== null ? (
            <>
              <Line
                x1={box.l}
                x2={width - box.r}
                y1={y(goal)}
                y2={y(goal)}
                stroke={colors.inkSoft}
                strokeWidth={1}
                strokeDasharray="4 4"
              />
              <SvgText x={box.l + 4} y={y(goal) - 5} fontSize={12} fill={colors.inkSoft} fontFamily={fonts.body}>
                Your goal {goal} kg
              </SvgText>
            </>
          ) : null}
          <Path d={path} stroke={colors.twin} strokeWidth={2} fill="none" strokeLinejoin="round" />
          {points.map((p, i) => (
            <Circle
              key={p.id}
              cx={x(times[i])}
              cy={y(p.value)}
              r={p.id === shown.id ? 6 : 4}
              fill={colors.twin}
              stroke={colors.surface}
              strokeWidth={2}
            />
          ))}
          {t1 !== t0 ? (
            <>
              <SvgText x={box.l} y={height - 6} fontSize={12} fill={colors.inkSoft} fontFamily={fonts.body}>
                {shortDay(points[0].day)}
              </SvgText>
              <SvgText
                x={width - box.r}
                y={height - 6}
                fontSize={12}
                textAnchor="end"
                fill={colors.inkSoft}
                fontFamily={fonts.body}>
                {shortDay(points[points.length - 1].day)}
              </SvgText>
            </>
          ) : null}
        </Svg>
        {points.map((p, i) => (
          <Pressable
            key={p.id}
            testID={`weight-${p.id}`}
            accessibilityRole="button"
            accessibilityLabel={`${shortDay(p.day)}: ${p.value} kg`}
            onPress={() => setPicked(p.id)}
            style={[styles.hit, { left: x(times[i]) - 18, top: y(p.value) - 18 }]}
          />
        ))}
      </View>
    </View>
  );
}

export type Bar = { day: string; value: number | null; complete: boolean };

/** One bar a day. An incomplete day is drawn hollow, because its real total is higher. */
export function DayBars({ title, bars, format }: { title: string; bars: Bar[]; format: (v: number) => string }) {
  const [width, onLayout] = useWidth();
  const [picked, setPicked] = useState<string | null>(null);
  const height = 96;
  const max = Math.max(...bars.map((b) => b.value ?? 0), 1);
  const slot = width / bars.length;
  const bar = Math.max(3, Math.min(24, slot - 2));
  const shown = bars.find((b) => b.day === picked);
  const text = (b: Bar) =>
    `${shortDay(b.day)}: ${b.value === null ? 'not recorded' : `${b.complete ? '' : 'at least '}${format(b.value)}`}`;
  return (
    <View onLayout={onLayout} testID={`bars-${title}`} style={{ gap: space.xs }}>
      <View style={styles.head}>
        <Txt variant="bodySmall" style={styles.readout}>
          {title}
        </Txt>
        <Txt variant="caption" accessibilityLiveRegion="polite">
          {shown ? text(shown) : 'Tap a day'}
        </Txt>
      </View>
      <View>
        <Svg width={width} height={height}>
          <Line x1={0} x2={width} y1={height - 1} y2={height - 1} stroke={colors.border} strokeWidth={1} />
          {bars.map((b, i) => {
            const cx = slot * i + slot / 2;
            if (b.value === null)
              return (
                <Line
                  key={b.day}
                  x1={cx - 3}
                  x2={cx + 3}
                  y1={height - 8}
                  y2={height - 8}
                  stroke={colors.grey}
                  strokeWidth={2}
                />
              );
            const h = Math.max(2, (b.value / max) * (height - 10));
            return (
              <Rect
                key={b.day}
                x={cx - bar / 2 + 1}
                y={height - 1 - h}
                width={bar - 2}
                height={h}
                rx={Math.min(4, bar / 3)}
                fill={b.complete ? colors.twin : colors.surface}
                stroke={colors.twin}
                strokeWidth={b.complete ? 0 : 1.5}
              />
            );
          })}
        </Svg>
        <View style={[StyleSheet.absoluteFill, { flexDirection: 'row' }]}>
          {bars.map((b) => (
            <Pressable
              key={b.day}
              accessibilityRole="button"
              accessibilityLabel={text(b)}
              onPress={() => setPicked(b.day)}
              style={{ flex: 1 }}
            />
          ))}
        </View>
      </View>
      <View style={styles.head}>
        <Txt variant="caption">{shortDay(bars[0].day)}</Txt>
        <Txt variant="caption">{shortDay(bars[bars.length - 1].day)}</Txt>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  hit: { position: 'absolute', width: 36, height: 36 },
  readout: { color: colors.ink, fontFamily: fonts.bodySemi },
  head: { flexDirection: 'row', justifyContent: 'space-between', gap: space.sm },
});
