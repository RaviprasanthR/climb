import { useQuery } from '@tanstack/react-query'
import { apiFetch } from '@/api/client'
import { formatDate } from '@/features/explore/api'
import { CorrectReading } from '@/features/home/CorrectReading'
import { type Reading, readingWhat } from '@/features/home/updateLine'

/** What email said about this job, newest first (007 FR-013). Nothing is shown when no email
 * mentioned it. */
export function UpdatesFromEmail({ jobId }: { jobId: string }) {
  const updates = useQuery({
    queryKey: ['job-updates', jobId],
    queryFn: () => apiFetch<{ items: Reading[] }>(`/jobs/${jobId}/updates`),
  })
  const items = updates.data?.items ?? []
  if (updates.isError)
    return (
      <p role="alert" className="text-danger text-sm">
        Could not load the updates from email.
      </p>
    )
  if (items.length === 0) return null
  return (
    <section aria-label="Updates from email" className="space-y-1 text-sm">
      <h2 className="font-semibold">Updates from email</h2>
      <ul className="space-y-1">
        {items.map((r) => (
          <li key={r.id}>
            <span className="ht-figure">{formatDate(r.received_at)}</span>: {readingWhat(r)}
            {r.subject ? <span className="text-muted-small"> · {r.subject}</span> : null}
            {r.change !== 'dismissed' && (
              <>
                {' '}
                <CorrectReading reading={r} />
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
