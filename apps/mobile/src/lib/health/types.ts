import type { HealthImport } from '@humantwin/api-client';

export type Sample = HealthImport['samples'][number];

/** The phone's health app. Reading only: nothing is ever written to it. */
export type HealthSource = {
  platform: HealthImport['platform'];
  name: string;
  /** 'missing': the health app is not installed or needs an update. 'unsupported': this build or phone has none. */
  status: () => Promise<'ready' | 'missing' | 'unsupported'>;
  /** Shows the phone's own permission screen. False when the phone says nothing was allowed. */
  connect: () => Promise<boolean>;
  read: (from: Date, to: Date) => Promise<Sample[]>;
  /** Where the user changes or withdraws the permission. */
  settingsHint: string;
};
