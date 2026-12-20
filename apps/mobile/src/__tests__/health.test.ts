import { beforeEach, describe, expect, it, jest } from '@jest/globals';

import {
  daysBetween,
  exerciseKind,
  exerciseSample,
  joinSleep,
  sleepSample,
  stepsSample,
  weightSample,
} from '@/lib/health/convert';
import { healthSource as android } from '@/lib/health/source.android';
import { healthSource as iphone } from '@/lib/health/source.ios';
import { isDue, windowStart } from '@/lib/health/sync';

const mockHC = {
  initialize: jest.fn(async () => true),
  getGrantedPermissions: jest.fn(async () => [{ accessType: 'read', recordType: 'Steps' }]),
  requestPermission: jest.fn(async (_p: unknown) => []),
  aggregateRecord: jest.fn(async (_r: unknown) => ({
    COUNT_TOTAL: 4200,
    dataOrigins: ['com.sec.android.app.shealth'],
  })),
  readRecords: jest.fn(async (_type: string, o: { pageToken?: string }) => ({
    records: [
      {
        metadata: { id: o.pageToken ? 'b' : 'a', dataOrigin: 'com.example.watch' },
        exerciseType: 79,
        startTime: '2026-12-18T08:00:00Z',
        endTime: '2026-12-18T08:30:00Z',
      },
    ],
    pageToken: o.pageToken ? undefined : 'next',
  })),
  ExerciseType: { WALKING: 79 },
};
jest.mock('expo-secure-store', () => ({ getItemAsync: jest.fn(), setItemAsync: jest.fn() }));
jest.mock('@/lib/api', () => ({ api: {}, unwrap: jest.fn() }));
jest.mock('expo', () => ({ isRunningInExpoGo: () => false }));
jest.mock('@/lib/queries', () => ({ useRefreshAfterChange: () => jest.fn() }));
jest.mock('@/lib/auth', () => ({ useAuth: () => ({ user: null }) }));
jest.mock('react-native-health-connect', () => mockHC);
const mockSample = (start: string, end: string, more: object) => ({
  uuid: start,
  startDate: new Date(start),
  endDate: new Date(end),
  sourceRevision: { source: { name: 'Apple Watch' } },
  ...more,
});
jest.mock('@kingstinct/react-native-healthkit', () => ({
  WorkoutActivityType: { 37: 'running' },
  queryStatisticsForQuantity: async () => ({ sumQuantity: undefined, sources: [] }),
  queryQuantitySamples: async () => [],
  queryCategorySamples: async () => [
    mockSample('2026-12-17T21:00:00Z', '2026-12-18T00:00:00Z', { value: 3 }),
    mockSample('2026-12-18T00:00:00Z', '2026-12-18T00:10:00Z', { value: 2 }),
    mockSample('2026-12-18T00:10:00Z', '2026-12-18T05:00:00Z', { value: 5 }),
  ],
  queryWorkoutSamples: async () => [
    mockSample('2026-12-18T08:00:00Z', '2026-12-18T08:20:00Z', { workoutActivityType: 37 }),
  ],
}));

beforeEach(() => {
  jest.clearAllMocks();
});
const NOW = new Date(2026, 11, 19, 10, 0);
const d = (h: number, m = 0, day = 18) => new Date(2026, 11, day, h, m);

describe('phone data to records', () => {
  it('leaves out what the phone does not really know', () => {
    expect(stepsSample(d(0), 0, null, NOW)).toBeNull();
    expect(weightSample('w', d(8), 4, null)).toBeNull();
    expect(sleepSample('s', d(8), d(8), null)).toBeNull();
    expect(exerciseSample('e', exerciseKind('RUNNING'), d(8), d(8), null)).toBeNull();
  });

  it('gives a day of steps one id, so the next import corrects it', () => {
    const a = stepsSample(d(0, 0, 19), 100, 'Phone', NOW);
    const b = stepsSample(d(0, 0, 19), 900, 'Phone', NOW);
    expect(a?.external_id).toBe('steps:2026-12-19');
    expect(b?.external_id).toBe(a?.external_id);
  });

  it('joins the stages of one night and never adds overlapping ones', () => {
    const night = [
      { start: d(23, 0, 17), end: d(2), origin: 'Watch' },
      { start: d(23, 30, 17), end: d(1), origin: 'Phone' },
      { start: d(2, 20), end: d(7), origin: 'Watch' },
      { start: d(15), end: d(15, 30), origin: 'Watch' },
    ];
    expect(joinSleep(night).map((s) => [s.start, s.end])).toEqual([
      [d(23, 0, 17), d(7)],
      [d(15), d(15, 30)],
    ]);
  });

  it('maps known exercises and keeps the name of any other', () => {
    expect(exerciseKind('RUNNING_TREADMILL').exercise).toBe('running');
    expect(exerciseKind('traditionalStrengthTraining').exercise).toBe('weights');
    expect(exerciseKind('HIKING')).toEqual({ exercise: 'other', name: 'Hiking' });
    expect(exerciseKind(undefined).exercise).toBe('other');
  });

  it('reads 30 days first, then a week, and at most once an hour', () => {
    expect(daysBetween(windowStart({ on: true, lastSync: null }, NOW), NOW)).toHaveLength(30);
    const before = (h: number) => ({ on: true, lastSync: new Date(NOW.getTime() - h * 3_600_000).toISOString() });
    expect(daysBetween(windowStart(before(2), NOW), NOW)).toHaveLength(7);
    expect(daysBetween(windowStart(before(24 * 12), NOW), NOW)).toHaveLength(13);
    expect([isDue(before(2), NOW), isDue(before(0.5), NOW), isDue({ ...before(2), on: false }, NOW)]).toEqual([true, false, false]); // prettier-ignore
  });
});

describe('Health Connect', () => {
  it('asks to read four kinds and to write nothing', async () => {
    await android?.connect();
    expect(mockHC.requestPermission.mock.calls[0][0]).toEqual(
      ['Steps', 'SleepSession', 'ExerciseSession', 'Weight'].map((recordType) => ({ accessType: 'read', recordType })),
    );
  });

  it('reads only what was allowed', async () => {
    const got = await android!.read(d(0), d(20));
    expect(got).toHaveLength(1);
    expect(got[0]).toMatchObject({ origin: 'Samsung Health', record: { record_type: 'steps', steps: 4200 } });
    expect(mockHC.readRecords).not.toHaveBeenCalled();
  });

  it('reads every page', async () => {
    mockHC.getGrantedPermissions.mockResolvedValueOnce([{ accessType: 'read', recordType: 'ExerciseSession' }]);
    const got = await android!.read(d(0), d(20));
    expect(got.map((s) => s.external_id)).toEqual(['a', 'b']);
    expect(got[0].record).toMatchObject({ exercise: 'walking', minutes: 30 });
  });
});

describe('Apple Health', () => {
  it('turns sleep stages into one night and leaves unknown steps out', async () => {
    const got = await iphone!.read(new Date('2026-12-17T12:00:00Z'), new Date('2026-12-18T20:00:00Z'));
    expect(got.map((s) => s.record.record_type)).toEqual(['sleep', 'exercise']);
    const sleep = got[0].record as { start: string; end: string };
    expect(Date.parse(sleep.end) - Date.parse(sleep.start)).toBe(8 * 3_600_000);
    expect(got[1].record).toMatchObject({ exercise: 'running', minutes: 20 });
  });

  it('never cuts a night that began before the first day', async () => {
    const got = await iphone!.read(new Date('2026-12-18T00:00:00Z'), new Date('2026-12-18T20:00:00Z'));
    expect(got.map((s) => s.record.record_type)).toEqual(['exercise']);
  });
});
