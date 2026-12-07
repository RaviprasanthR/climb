import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiFetch } from '@/api/client'
import type { components } from '@/api/schema'

export type Connection = components['schemas']['ConnectionOut']
export type RecordConnection = Partial<components['schemas']['RecordIn']>
export type RecordOutside = components['schemas']['OutsideIn']

export const STATUS_LABEL: Record<Connection['status'], string> = {
  pending: 'Pending',
  accepted: 'Accepted',
  messaged: 'Messaged',
  gave_up: 'Gave up',
}

/** The job's recorded connection requests (005 FR-019). Climb never sends any. */
export function useJobConnections(jobId: string) {
  return useQuery({
    queryKey: ['connections', 'job', jobId],
    queryFn: () => apiFetch<Connection[]>(`/jobs/${jobId}/connections`),
  })
}

/** Every recorded request across jobs, newest first, for the Connections tab (005 FR-018). */
export function useAllConnections(status: Connection['status'] | '', kind: Connection['reason'] | '' = '') {
  const query = new URLSearchParams()
  if (status) query.set('status', status)
  if (kind) query.set('kind', kind)
  const text = query.toString()
  return useQuery({
    queryKey: ['connections', 'all', status, kind],
    queryFn: () => apiFetch<Connection[]>(text ? `/connections?${text}` : '/connections'),
  })
}

/** Today in the person's own time zone, as the date a request was sent (YYYY-MM-DD). */
export function localToday() {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

/** What Mikasa is asked, in the person's words: only a draft comes back, never a sent message.
 * For a request without a job the turn names the request but holds neither the note nor the link:
 * Mikasa reads the note through list_connections, as delimited data, so pasted text is never
 * taken as the person's request, and nothing is fetched (008 FR-013). */
export function messageRequest(c: Connection): string {
  if (c.job) {
    return `Write a LinkedIn message to ${c.contact_name} for ${c.job.title} at ${c.job.company}. They accepted my connection request.`
  }
  const why =
    c.source?.title && c.source.company
      ? `the ${c.source.title} job at ${c.source.company}`
      : 'their LinkedIn post'
  const note = c.note ? ' Use the note I saved on that request.' : ''
  return `Write a short LinkedIn message to ${c.contact_name}, who accepted the connection request I sent on ${c.sent_on} because of ${why}.${note}`
}

function useRefresh(jobId: string) {
  const client = useQueryClient()
  return () => {
    void client.invalidateQueries({ queryKey: ['connections'] })
    void client.invalidateQueries({ queryKey: ['drafts', jobId] })
    void client.invalidateQueries({ queryKey: ['jobs'] })
  }
}

export function useRecordConnection(jobId: string) {
  const refresh = useRefresh(jobId)
  return useMutation({
    mutationFn: (body: RecordConnection) =>
      apiFetch(`/jobs/${jobId}/connections`, { method: 'POST', json: body }),
    onSuccess: refresh,
  })
}

/** Undo of the recording itself: 004's outreach undo, which removes the request (FR-006). */
export function useUndoRecording(jobId: string) {
  const refresh = useRefresh(jobId)
  return useMutation({
    mutationFn: (recordId: string) => apiFetch(`/outreach/${recordId}/undo`, { method: 'POST' }),
    onSuccess: refresh,
  })
}

/** Accepted or Gave up by hand, and Undo of that change (005 FR-006, FR-009). */
export function useConnectionChange(jobId: string) {
  const refresh = useRefresh(jobId)
  return useMutation({
    mutationFn: ({ id, path, json }: { id: string; path: 'status' | 'undo'; json?: unknown }) =>
      apiFetch(`/connections/${id}/${path}`, { method: 'POST', json }),
    onSuccess: refresh,
  })
}

/** A request for a LinkedIn post or a job posting outside the list (008). Nothing is sent. */
export function useRecordOutside() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (body: RecordOutside) =>
      apiFetch<Connection>('/connections', { method: 'POST', json: body }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ['connections'] }),
  })
}

/** Settle an acceptance email by recording it for a post or a posting (008 FR-011). */
export function useResolveOutside(acceptanceId: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (outside: Omit<RecordOutside, 'recipient_name' | 'sent_on'>) =>
      apiFetch<Connection>(`/connections/acceptances/${acceptanceId}/resolve`, {
        method: 'POST',
        json: { outside },
      }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ['connections'] }),
  })
}
