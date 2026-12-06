import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, apiFetch } from '@/api/client'
import { Button } from '@/components/ui/button'
import { usePipelineJobs } from '@/features/explore/api'
import type { Reading } from './updateLine'

const URL = '/mail/applications'

const REASON: Record<string, string> = {
  no_job: 'No job in In pipeline matches this email.',
  two_jobs: 'Two jobs could match this email.',
  no_company: 'The email does not say which company it is from.',
  not_sure: 'Climb could not tell what this email says.',
  ai_not_job: 'The AI thought this was not about one of your applications.',
  closed_job: 'This job already ended, so Climb did not change it.',
}

function problem(error: unknown): string {
  return error instanceof ApiError ? error.message : 'That did not work. Please try again.'
}

function day(value: string): string {
  return new Date(value).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

function Waiting({ r, act }: { r: Reading; act: (path: string, json?: unknown) => void }) {
  const jobs = usePipelineJobs()
  const [picked, setPicked] = useState('')
  const options = (jobs.data?.pages ?? []).flatMap((page) => page.items)
  const offered = r.reason === 'two_jobs' || r.reason === 'closed_job'
  const label = r.subject ?? 'this email'
  return (
    <li className="space-y-1">
      <p>
        <span className="font-medium">{r.sender ?? 'An email'}</span>
        {r.subject ? `, “${r.subject}”` : ''} ({day(r.received_at)})
      </p>
      <p className="text-muted-foreground">{REASON[r.reason ?? ''] ?? REASON.not_sure}</p>
      <div className="flex flex-wrap items-center gap-2">
        {offered ? (
          r.candidates.map((c) => (
            <Button
              key={c.id}
              type="button"
              size="sm"
              variant="outline"
              onClick={() => act(`${r.id}/resolve`, { job_id: c.id })}
            >
              This is the job: {c.title}
            </Button>
          ))
        ) : (
          <>
            <select
              aria-label={`Job for ${label}`}
              className="rounded-md border border-divider bg-surface px-2 py-1"
              value={picked}
              onChange={(e) => setPicked(e.target.value)}
            >
              <option value="">Choose a job</option>
              {options.map((job) => (
                <option key={job.id} value={job.id}>
                  {job.company_name}, {job.role ?? job.title}
                </option>
              ))}
            </select>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={!picked}
              onClick={() => act(`${r.id}/resolve`, { job_id: picked })}
            >
              This is the job
            </Button>
          </>
        )}
        {(r.event === 'applied' || r.event === 'rejected') && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => act(`${r.id}/resolve`, { add_as_new: true })}
          >
            Add as new
          </Button>
        )}
        <Button type="button" size="sm" variant="ghost" onClick={() => act(`${r.id}/dismiss`)}>
          Dismiss
        </Button>
      </div>
    </li>
  )
}

/** The emails that wait for the person (007 FR-015, US3-AS8): each with its sender, subject, date
 * and why it waits, and the ways to settle it. Nothing when none waits. */
export function WaitingUpdates() {
  const client = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const notice = useQuery({
    queryKey: ['applications-notice'],
    queryFn: () => apiFetch<{ changed?: number; waiting?: number }>(`${URL}/notice`),
    refetchOnWindowFocus: false,
  })
  const waiting = notice.data?.waiting ?? 0
  const list = useQuery({
    queryKey: ['applications'],
    queryFn: () => apiFetch<{ items: Reading[] }>(URL),
    enabled: waiting > 0,
  })
  const settle = useMutation({
    mutationFn: ({ path, json }: { path: string; json?: unknown }) =>
      apiFetch(`${URL}/${path}`, { method: 'POST', json }),
    onSuccess: () => {
      setError(null)
      void client.invalidateQueries({ queryKey: ['applications'] })
      void client.invalidateQueries({ queryKey: ['applications-notice'] })
      void client.invalidateQueries({ queryKey: ['jobs'] })
    },
    onError: (e) => setError(problem(e)),
  })

  const items = (list.data?.items ?? []).filter((r) => r.change === 'waiting')
  if (waiting === 0 || items.length === 0) return null
  return (
    <section id="waiting-updates" aria-label="Emails waiting for you" className="rounded-lg bg-surface px-4 py-3 text-sm">
      <h2 className="font-semibold">
        {items.length === 1 ? '1 email is waiting for you' : `${items.length} emails are waiting for you`}
      </h2>
      {error && (
        <p role="alert" className="mt-2 text-danger">
          {error}
        </p>
      )}
      <ul className="mt-2 space-y-3">
        {items.map((r) => (
          <Waiting key={r.id} r={r} act={(path, json) => settle.mutate({ path, json })} />
        ))}
      </ul>
    </section>
  )
}
