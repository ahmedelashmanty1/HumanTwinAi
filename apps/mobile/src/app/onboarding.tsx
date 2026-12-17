/**
 * Onboarding (docs/plan/08_UX_UI_GUIDELINES.md): short and skippable. Explains the twin and the five checks, then
 * collects about-you, allergies (explicit "none"; blank stays unknown), conditions and a goal. Saving creates the
 * first twin version; medicines are added right after, each with its exact product.
 */
import type { DeclaredList } from '@humantwin/api-client';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { View } from 'react-native';

import { Button, FormError, Notice, Pill } from '@/components/form';
import { statusPill } from '@/components/medication';
import {
  AboutForm,
  aboutFromProfile,
  aboutToBody,
  DeclaredEditor,
  GoalForm,
  goalToBody,
  type AboutDraft,
  type AboutErrors,
  type GoalDraft,
} from '@/components/profile';
import { Card, Page, Txt } from '@/components/ui';
import { useAuth } from '@/lib/auth';
import { useAddGoal, useIdempotencyKey, useMedications, useSaveProfile } from '@/lib/queries';
import { colors, fonts, space } from '@/theme/tokens';

const STEPS = ['Welcome', 'About you', 'Allergies', 'Conditions', 'Goal'] as const;
const CHECKS = [
  ['Foods known', 'every food in the meal is identified'],
  ['Allergies', 'nothing in it matches an allergy you listed'],
  ['Medicines', 'no known food–medicine conflict for your exact products'],
  ['Clinical limits', 'within the limits that apply to you'],
  ['Twin version', 'it was checked on your latest twin'],
] as const;

export default function Onboarding() {
  const router = useRouter();
  const { user } = useAuth();
  const [step, setStep] = useState(0);
  const [about, setAbout] = useState<AboutDraft>(() => ({ ...aboutFromProfile(undefined), name: user?.name ?? '' }));
  const [aboutErrors, setAboutErrors] = useState<AboutErrors>({});
  const [allergies, setAllergies] = useState<DeclaredList>({ declared: 'unknown', items: [] });
  const [conditions, setConditions] = useState<DeclaredList>({ declared: 'unknown', items: [] });
  const [goal, setGoal] = useState<GoalDraft>({ type: null, target: '', date: '' });
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<number | null>(null);
  const save = useSaveProfile();
  const addGoal = useAddGoal();
  const goalKey = useIdempotencyKey();
  const meds = useMedications();

  const next = () => {
    if (step === 1) {
      const { errors } = aboutToBody(about);
      setAboutErrors(errors);
      if (Object.keys(errors).length) return;
    }
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  };

  const finish = async () => {
    setError(null);
    const { body, errors } = aboutToBody(about);
    if (Object.keys(errors).length) {
      setAboutErrors(errors);
      setStep(1);
      return;
    }
    try {
      const saved = await save.mutateAsync({ ...body, allergies, conditions });
      let version = saved.twin_version ?? saved.profile.twin.current_version;
      if (goal.type) {
        const g = goalToBody(goal);
        if (g.error || !g.body) return setError(g.error);
        const added = await addGoal.mutateAsync({ body: g.body, key: goalKey.key });
        version = added.twin_version ?? version;
      }
      setDone(version);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save. Try again.');
    }
  };

  if (done !== null) {
    return (
      <Page>
        <Card>
          <Txt variant="title">Your twin is ready</Txt>
          <Pill text={`Twin version ${done}`} tone="ok" />
          <Txt variant="body">
            Every change you confirm from now on makes a new version. You can see them all in Me → Twin history.
          </Txt>
        </Card>
        <Txt variant="body">Do you take any medicines? Add them with the exact product from the box.</Txt>
        <Button title="Add a medicine" kind="secondary" onPress={() => router.push('/medications/add')} />
        {(meds.data ?? []).map((m) => (
          <Card key={m.medication_id}>
            <Txt variant="body">{m.name}</Txt>
            {statusPill(m.matching_status)}
          </Card>
        ))}
        <Button testID="go-today" title="Go to Today" onPress={() => router.replace('/')} />
      </Page>
    );
  }

  return (
    <Page>
      <Txt variant="caption">
        Step {step + 1} of {STEPS.length} · {STEPS[step]}
      </Txt>

      {step === 0 ? (
        <View style={{ gap: space.md }}>
          <Txt variant="title">Your digital twin</Txt>
          <Txt variant="body">
            The twin is a versioned record of your health context: body, allergies, conditions, medicines and goals.
            Meal suggestions are checked against it.
          </Txt>
          <Card>
            <Txt variant="heading">Five checks on every meal</Txt>
            {CHECKS.map(([name, what]) => (
              <Txt key={name} variant="bodySmall">
                •{' '}
                <Txt variant="bodySmall" style={{ fontFamily: fonts.bodySemi, color: colors.ink }}>
                  {name}
                </Txt>
                : {what}
              </Txt>
            ))}
            <Txt variant="caption">
              We show which checks passed and what they were based on. We never give an overall verdict.
            </Txt>
          </Card>
          <Notice>Anything you skip stays unknown. Unknown is never treated as “none” or zero.</Notice>
        </View>
      ) : null}

      {step === 1 ? <AboutForm value={about} onChange={setAbout} errors={aboutErrors} showContext={false} /> : null}
      {step === 2 ? <DeclaredEditor kind="allergies" value={allergies} onChange={setAllergies} /> : null}
      {step === 3 ? <DeclaredEditor kind="conditions" value={conditions} onChange={setConditions} /> : null}
      {step === 4 ? <GoalForm value={goal} onChange={setGoal} /> : null}

      <FormError message={error} />
      <View style={{ gap: space.sm }}>
        {step < STEPS.length - 1 ? (
          <Button testID="next" title={step === 0 ? 'Start' : 'Next'} onPress={next} />
        ) : (
          <Button testID="finish" title="Save my twin" onPress={finish} busy={save.isPending || addGoal.isPending} />
        )}
        {step > 0 ? <Button title="Back" kind="quiet" onPress={() => setStep((s) => s - 1)} /> : null}
        {step < STEPS.length - 1 ? (
          <Button title="Skip for now" kind="quiet" onPress={step === 0 ? () => router.replace('/') : next} />
        ) : null}
      </View>
    </Page>
  );
}
