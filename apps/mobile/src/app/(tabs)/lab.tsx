import { ComingSoon, Screen } from '@/components/ui';

export default function TwinLabScreen() {
  return (
    <Screen title="Twin Lab" subtitle="Compare choices: today, over weeks, and blood-sugar load.">
      <ComingSoon what="What-if simulation" increment="Increment 6" />
    </Screen>
  );
}
