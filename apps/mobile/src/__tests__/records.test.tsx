import { beforeEach, describe, expect, it, jest } from '@jest/globals';
import type { DailyRecord, Progress, QuickAdd as QuickAddResult } from '@humantwin/api-client';
import { fireEvent, render, screen } from '@testing-library/react-native';

import ProgressScreen from '@/app/progress';
import { weightScale } from '@/components/charts';
import { QuickAdd, RecordForm, RecordRow } from '@/components/records';
import { describeChange } from '@/components/twin';
import { describeTarget, draftFromRecord, draftToBody, emptyDraft, formatMinutes } from '@/lib/records';

const mockPush = jest.fn();
const mockParse = jest.fn<(text: string, at: string) => Promise<QuickAddResult>>();
const mockAdd = jest.fn(async (_v: unknown) => ({ twin_version: 9, records: [] }));
let mockProgress: Progress | undefined;

jest.mock('expo-router', () => ({ useRouter: () => ({ push: mockPush }) }));
jest.mock('@/lib/queries', () => ({
  parseQuickAdd: (text: string, at: string) => mockParse(text, at),
  useAddRecords: () => ({ mutateAsync: mockAdd, isPending: false, error: null }),
  useIdempotencyKey: () => ({ key: 'k', renew: jest.fn() }),
  useExercises: () => ({ data: [{ key: 'walking', label: 'Walking' }] }),
  useProgress: () => ({ data: mockProgress, isLoading: false, error: null, refetch: jest.fn() }),
}));

beforeEach(() => {
  jest.clearAllMocks();
});

const NOW = new Date(2026, 11, 19, 10, 30);
const record = (over: object) =>
  ({
    record_id: 'r',
    record_type: 'exercise',
    label: 'Walking',
    exercise: 'walking',
    value: 30,
    unit: 'min',
    event_time: '2026-12-19T09:00:00Z',
    end_time: null,
    local_date: '2026-12-19',
    time_known: true,
    distance_km: null,
    estimate: null,
    ...over,
  }) as unknown as DailyRecord;

describe('draftToBody', () => {
  it('puts 23:00 to 07:00 across midnight, ending on the chosen day', () => {
    const d = { ...emptyDraft('sleep', NOW), asleep: '23:00', time: '07:00' };
    const { body } = draftToBody(d, NOW);
    expect(body).toMatchObject({ record_type: 'sleep' });
    const sleep = body as { start: string; end: string };
    expect(sleep.start.slice(0, 16)).toBe('2026-12-18T23:00');
    expect(sleep.end.slice(0, 16)).toBe('2026-12-19T07:00');
  });

  it('keeps an afternoon nap on one day and rejects a future wake-up', () => {
    const nap = draftToBody({ ...emptyDraft('sleep', NOW), asleep: '08:00', time: '09:00' }, NOW);
    expect((nap.body as { start: string }).start.slice(0, 10)).toBe('2026-12-19');
    expect(draftToBody({ ...emptyDraft('sleep', NOW), asleep: '23:00', time: '11:00' }, NOW).error).toMatch(/future/);
  });

  it('never turns a missing answer into a zero', () => {
    for (const kind of ['stress', 'energy', 'steps', 'weight', 'exercise', 'activity', 'symptom', 'routine'] as const)
      expect(draftToBody(emptyDraft(kind, NOW), NOW).body).toBeNull();
    expect(draftToBody({ ...emptyDraft('stress', NOW), score: '0' }, NOW).body).toMatchObject({ score: 0 });
    expect(draftToBody({ ...emptyDraft('symptom', NOW), name: 'Headache' }, NOW).body).toMatchObject({
      severity: null,
    });
  });

  it('reopens a record with the values it was saved with', () => {
    const r = record({ record_type: 'sleep', label: null, value: 390, exercise: null });
    expect(draftFromRecord(r)).toMatchObject({ kind: 'sleep', onlyDuration: true, value: '6.5' });
  });
});

describe('wording', () => {
  it('formats minutes, targets and the weight scale', () => {
    expect([45, 480, 450].map(formatMinutes)).toEqual(['45 min', '8 h', '7 h 30 min']);
    const t = (over: object) =>
      describeTarget({
        key: 'sodium',
        label: 'Sodium',
        unit: 'mg/day',
        lower: null,
        upper: null,
        note: '',
        ...over,
      } as never);
    expect(t({ upper: 2300 })).toBe('up to 2,300 mg a day');
    expect(t({ lower: 1900, upper: 2500, unit: 'kcal' })).toBe('1,900–2,500 kcal a day');
    expect(weightScale([70, 70], null)).toEqual([69, 71]);
  });

  it('names only what was recorded in a twin change', () => {
    const text = describeChange({
      section: 'lifestyle',
      label: '2026-12-19',
      change: 'added',
      before: null,
      after: { sleep_min: '480' },
    } as never);
    expect(text).toMatch(/: slept 8 h$/);
  });

  it('calls the energy number an estimate', async () => {
    const estimate = { kcal: 118, method: 'Estimate, not measured', source: null };
    await render(<RecordRow record={record({ estimate })} onPress={() => {}} />);
    expect(screen.getByText('About 118 kcal (estimate)')).toBeTruthy();
  });
});

describe('QuickAdd', () => {
  it('shows what it understood and saves only after Save', async () => {
    const at = '2026-12-19T10:30:00+02:00';
    mockParse.mockResolvedValue({
      language: 'ar',
      hint: null,
      message: null,
      records: [{ record_type: 'exercise', exercise: 'walking', minutes: 30, at, time_known: false }],
    } as unknown as QuickAddResult);
    await render(<QuickAdd />);
    await fireEvent.changeText(screen.getByTestId('quick-text'), 'مشيت ٣٠ دقيقة');
    await fireEvent.press(screen.getByTestId('quick-understand'));
    expect(await screen.findByText('Walking: 30 min, on 2026-12-19')).toBeTruthy();
    expect(mockAdd).not.toHaveBeenCalled();
    await fireEvent.press(screen.getByTestId('quick-save'));
    expect(mockAdd.mock.calls[0][0]).toMatchObject({ key: 'k', records: [{ minutes: 30 }] });
  });

  it('keeps a distance, asks how long, and lets the time stay unknown', async () => {
    const walk = { record_type: 'exercise', exercise: 'walking', distance_km: '5', at: '2026-12-19T10:30:00+02:00' };
    mockParse.mockResolvedValue({
      language: 'en',
      hint: null,
      message: null,
      read_by: 'model',
      records: [walk],
    } as never);
    await render(<QuickAdd />);
    await fireEvent.changeText(screen.getByTestId('quick-text'), 'walked 5 km');
    await fireEvent.press(screen.getByTestId('quick-understand'));
    expect(await screen.findByText('Walking: 5 km, time unknown, on 2026-12-19')).toBeTruthy();
    expect(screen.getByText(/Read by a language model/)).toBeTruthy();
    await fireEvent.changeText(screen.getByTestId('minutes-0'), 'an hour');
    await fireEvent.press(screen.getByTestId('quick-save'));
    expect(mockAdd).not.toHaveBeenCalled();
    await fireEvent.changeText(screen.getByTestId('minutes-0'), '60');
    await fireEvent.press(screen.getByTestId('quick-save'));
    expect(mockAdd.mock.calls[0][0]).toMatchObject({ records: [{ distance_km: '5', minutes: 60 }] });
  });

  it('saves nothing it did not understand and points to the right screen', async () => {
    mockParse.mockResolvedValue({ language: 'en', hint: 'meal', message: 'Nothing was saved.', records: [] } as never);
    await render(<QuickAdd />);
    await fireEvent.changeText(screen.getByTestId('quick-text'), 'I ate koshari');
    await fireEvent.press(screen.getByTestId('quick-understand'));
    expect(await screen.findByText('Nothing was saved.')).toBeTruthy();
    expect(screen.queryByTestId('quick-save')).toBeNull();
    await fireEvent.press(screen.getByText('Add a meal'));
    expect(mockPush).toHaveBeenCalledWith('/meals/add');
  });
});

describe('RecordForm', () => {
  it('asks for a score instead of assuming one', async () => {
    const onSubmit = jest.fn();
    await render(
      <RecordForm initial={emptyDraft('stress', new Date())} submitLabel="Save" busy={false} onSubmit={onSubmit} />,
    );
    await fireEvent.press(screen.getByTestId('save-record'));
    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText('Choose a number from 0 to 10.')).toBeTruthy();
  });
});

const progressDay = (date: string, over: object = {}) => ({
  date,
  nutrition: null,
  sleep_min: null,
  exercise_min: null,
  exercise_min_complete: true,
  exercise_km: null,
  exercise_kcal_estimated: null,
  exercise_kcal_complete: true,
  steps: null,
  stress: null,
  ...over,
});
const progress = (over: object = {}) =>
  ({
    days: [progressDay('2026-12-18'), progressDay('2026-12-19', { sleep_min: 480 })],
    weights: [],
    averages: [],
    nutrition_total: null,
    days_with_meals: 0,
    targets: [],
    targets_missing: 'Add your date of birth to see references.',
    recommendations: { released: 2, outdated: 1, withheld: 0, needs_information: 0, incomplete: 0 },
    adherence: { followed: 1, partly: 0, declined: 0, unanswered: 1 },
    ...over,
  }) as unknown as Progress;

describe('Progress screen', () => {
  it('shows a day without a record as not recorded, and no target without a source', async () => {
    mockProgress = progress();
    await render(<ProgressScreen />);
    expect(screen.getByLabelText(/18.*: not recorded/)).toBeTruthy();
    expect(screen.getByLabelText(/19.*: 8 h/)).toBeTruthy();
    expect(screen.queryByTestId('bars-Steps')).toBeNull();
    expect(screen.queryByTestId('target-sodium')).toBeNull();
    expect(screen.getByText('Add your date of birth to see references.')).toBeTruthy();
    expect(screen.getByTestId('adherence')).toHaveTextContent(/1 eaten.*1 without an answer/);
    expect(JSON.stringify(screen.toJSON())).not.toMatch(/\b(un)?safe\b/i);
  });

  it('reads out the weight that is tapped', async () => {
    const weight = (record_id: string, day: string, value_kg: number) => ({
      record_id,
      local_date: day,
      measured_at: `${day}T08:00:00Z`,
      value_kg,
    });
    mockProgress = progress({ weights: [weight('a', '2026-12-13', 71.2), weight('b', '2026-12-17', 70.1)] });
    await render(<ProgressScreen />);
    expect(screen.getByText(/^70.1 kg/)).toBeTruthy();
    await fireEvent.press(screen.getByTestId('weight-a'));
    expect(screen.getByText(/^71.2 kg/)).toBeTruthy();
  });

  it('links each reference to its source', async () => {
    const source = { name: 'DRI for Sodium', url: 'https://example.org' };
    mockProgress = progress({
      targets_missing: null,
      targets: [{ key: 'sodium', label: 'Sodium', unit: 'mg/day', lower: null, upper: 2300, note: 'Adults', source }],
    });
    await render(<ProgressScreen />);
    expect(screen.getByText('Sodium: up to 2,300 mg a day')).toBeTruthy();
    expect(screen.getByText('DRI for Sodium ↗')).toBeTruthy();
  });
});
