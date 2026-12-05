import { useMutation } from '@tanstack/react-query'
import { apiFetch } from '@/api/client'
import { type JobDetail, useRefreshing } from '@/features/explore/api'

export type Outcome = 'rejected' | 'offer' | 'closed'

export const OUTCOME_LABEL: Record<Outcome, string> = {
  rejected: 'Rejected',
  offer: 'Offer',
  closed: 'Closed',
}

/** Set (PUT) or clear (DELETE) how an application ended (007 Q1). */
export function useOutcome(id: string) {
  const refresh = useRefreshing()
  const set = useMutation({
    mutationFn: (outcome: Outcome) =>
      apiFetch<JobDetail>(`/jobs/${id}/outcome`, {
        method: 'PUT',
        json: { outcome },
      }),
    onSuccess: refresh,
  })
  const clear = useMutation({
    mutationFn: () => apiFetch<JobDetail>(`/jobs/${id}/outcome`, { method: 'DELETE' }),
    onSuccess: refresh,
  })
  return { set, clear }
}
