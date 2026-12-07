import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { apiFetch } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useJobChoices } from '@/features/assistant/api'
import type { Connection } from './connectionsApi'

/** Put a request for a post or a posting on a job in the list, once the job is added (008 US6).
 * It then shows on the job page; Undo on the row returns it for 7 days. Nothing is sent. */
export function AttachToJob({ item }: { item: Connection }) {
  const client = useQueryClient()
  const [open, setOpen] = useState(false)
  const [job, setJob] = useState('')
  const jobs = useJobChoices(open)
  const attach = useMutation({
    mutationFn: () =>
      apiFetch<Connection>(`/connections/${item.id}/attach`, {
        method: 'POST',
        json: { job_ref: `job:${job}` },
      }),
    onSuccess: () => {
      setOpen(false)
      void client.invalidateQueries({ queryKey: ['connections'] })
      void client.invalidateQueries({ queryKey: ['jobs'] })
    },
  })

  if (!open)
    return (
      <Button type="button" size="sm" variant="outline" onClick={() => setOpen(true)}>
        Attach to a job
      </Button>
    )
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <select
        aria-label={`Job for ${item.contact_name}`}
        className="rounded-lg border border-slate bg-background px-2 py-1 text-sm"
        value={job}
        onChange={(e) => setJob(e.target.value)}
      >
        <option value="">Pick a job</option>
        {(jobs.data ?? []).map((j) => (
          <option key={j.id} value={j.id}>
            {j.title} at {j.company_name}
          </option>
        ))}
      </select>
      <Button
        type="button"
        size="sm"
        disabled={job === '' || attach.isPending}
        onClick={() => attach.mutate()}
      >
        Attach
      </Button>
      <Button type="button" size="sm" variant="ghost" onClick={() => setOpen(false)}>
        Cancel
      </Button>
      {attach.isError && (
        <span role="alert" className="text-sm text-danger">
          {attach.error.message}
        </span>
      )}
    </span>
  )
}
