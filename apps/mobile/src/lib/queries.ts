/** Data hooks for the profile, medications and twin. Every change refreshes the profile and the twin. */
import { newIdempotencyKey, type GoalIn, type LabIn, type MedicationIn, type ProfileIn } from '@humantwin/api-client';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';

import { api, unwrap } from './api';

export const keys = {
  profile: ['profile'] as const,
  twin: ['twin'] as const,
  versions: ['twin', 'versions'] as const,
  medications: ['medications'] as const,
  medication: (id: string) => ['medications', id] as const,
  allergens: ['allergens'] as const,
};

export function useProfile() {
  return useQuery({ queryKey: keys.profile, queryFn: async () => unwrap(await api.GET('/api/v1/profile')) });
}

export function useTwin() {
  return useQuery({ queryKey: keys.twin, queryFn: async () => unwrap(await api.GET('/api/v1/twin')) });
}

export function useTwinVersions() {
  return useQuery({
    queryKey: keys.versions,
    queryFn: async () => unwrap(await api.GET('/api/v1/twin/versions')),
  });
}

export function useAllergenGroups() {
  return useQuery({
    queryKey: keys.allergens,
    queryFn: async () => unwrap(await api.GET('/api/v1/profile/allergens')),
    staleTime: Infinity,
  });
}

export function useMedications() {
  return useQuery({ queryKey: keys.medications, queryFn: async () => unwrap(await api.GET('/api/v1/medications')) });
}

export function useMedication(id: string) {
  return useQuery({
    queryKey: keys.medication(id),
    queryFn: async () =>
      unwrap(await api.GET('/api/v1/medications/{medication_id}', { params: { path: { medication_id: id } } })),
  });
}

export async function lookupMedication(name: string, route: MedicationIn['route'] = 'oral') {
  return unwrap(await api.GET('/api/v1/medications/lookup', { params: { query: { name, route } } }));
}

function useRefreshAfterChange() {
  const qc = useQueryClient();
  return () =>
    Promise.all([
      qc.invalidateQueries({ queryKey: keys.profile }),
      qc.invalidateQueries({ queryKey: keys.twin }),
      qc.invalidateQueries({ queryKey: keys.medications }),
    ]);
}

/**
 * One Idempotency-Key per form: a retry of the same submission reuses it, so the server creates the record once
 * (CI02). After a success the key is renewed for the next, different submission.
 */
export function useIdempotencyKey() {
  const [key, setKey] = useState(newIdempotencyKey);
  return { key, renew: () => setKey(newIdempotencyKey()) };
}

export function useSaveProfile() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async (body: ProfileIn) => unwrap(await api.PUT('/api/v1/profile', { body })),
    onSuccess: refresh,
  });
}

export function useAddGoal() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ body, key }: { body: GoalIn; key: string }) =>
      unwrap(await api.POST('/api/v1/profile/goals', { body, params: { header: { 'Idempotency-Key': key } } })),
    onSuccess: refresh,
  });
}

export function useReviseGoal() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: GoalIn }) =>
      unwrap(await api.PUT('/api/v1/profile/goals/{goal_id}', { body, params: { path: { goal_id: id } } })),
    onSuccess: refresh,
  });
}

export function useEndGoal() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE('/api/v1/profile/goals/{goal_id}', { params: { path: { goal_id: id } } })),
    onSuccess: refresh,
  });
}

export function useAddLab() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ body, key }: { body: LabIn; key: string }) =>
      unwrap(await api.POST('/api/v1/profile/labs', { body, params: { header: { 'Idempotency-Key': key } } })),
    onSuccess: refresh,
  });
}

export function useCorrectLab() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: LabIn }) =>
      unwrap(await api.PUT('/api/v1/profile/labs/{lab_result_id}', { body, params: { path: { lab_result_id: id } } })),
    onSuccess: refresh,
  });
}

export function useAddMedication() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ body, key }: { body: MedicationIn; key: string }) =>
      unwrap(await api.POST('/api/v1/medications', { body, params: { header: { 'Idempotency-Key': key } } })),
    onSuccess: refresh,
  });
}

export function useCorrectMedication() {
  const refresh = useRefreshAfterChange();
  return useMutation({
    mutationFn: async ({ id, body }: { id: string; body: MedicationIn }) =>
      unwrap(await api.PUT('/api/v1/medications/{medication_id}', { body, params: { path: { medication_id: id } } })),
    onSuccess: refresh,
  });
}
