import { ComingSoon, Screen } from '@/components/ui';

export default function LogScreen() {
  return (
    <Screen title="Log" subtitle="Meals and daily records, with their edit history.">
      <ComingSoon what="Manual meals and history" increment="Increment 2" />
      <ComingSoon what="Meals by photo" increment="Increment 3" />
      <ComingSoon what="Activity, sleep and weight" increment="Increment 5" />
    </Screen>
  );
}
