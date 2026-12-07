import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Loader2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ApiError, apiFetch } from '@/api/client'
import type { components } from '@/api/schema'
import { Button } from '@/components/ui/button'
import { ApplicationCounts } from './ApplicationCounts'
import { useMailConnection, useStartMailCheck } from './api'

type Latest = components['schemas']['LatestCheckOut']

const KEY = ['mail', 'latest-check', 'updates'] as const
// a check the server never closed (it died mid-check) must not lock the button for good
const STALE_MS = 30 * 60 * 1000
const FAILED: Record<string, string> = {
  stopped: 'The last check was stopped.',
  access_ended: 'The last check did not finish: Gmail access has ended.',
  gmail_unavailable: 'The last check did not finish: Gmail did not answer.',
  failed: 'The last check did not finish.',
}

/** "Check for updates" on the Jobs page (007 US6): reads application emails only, beside a
 * search. A second press shows the check that runs. Nothing is shown until Gmail is connected. */
export function CheckForUpdates() {
  const client = useQueryClient()
  const connection = useMailConnection()
  const start = useStartMailCheck('updates')
  const latest = useQuery({
    queryKey: KEY,
    queryFn: () => apiFetch<Latest | null>('/mail/checks/latest?scope=updates'),
    refetchOnWindowFocus: false,
    refetchInterval: (query) => (query.state.data?.ended === null ? 2000 : false),
  })
  const check = latest.data ?? null
  const [openedAt] = useState(Date.now) // checked when the page opens, which is when a dead check shows
  const open = check !== null && check.ended === null
  const stale = open && openedAt - new Date(check.started_at).getTime() > STALE_MS
  const running = start.isPending || (open && !stale)
  const wasRunning = useRef(false)
  useEffect(() => {
    // when a check ends, what it changed is shown: the notice, the waiting list and the jobs
    if (wasRunning.current && !running) {
      for (const key of ['applications', 'applications-notice', 'jobs', 'job-updates'])
        void client.invalidateQueries({ queryKey: [key] })
    }
    wasRunning.current = running
  }, [running, client])

  if (connection.data?.state !== 'connected') return null
  const refused = start.error instanceof ApiError && start.error.problem.reason !== 'check_running'
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button
        type="button"
        variant="outline"
        disabled={running}
        aria-busy={running}
        onClick={() =>
          start.mutate(undefined, {
            // a second press: show the check that runs, not an error
            onSettled: () => void client.invalidateQueries({ queryKey: KEY }),
          })
        }
      >
        {running && <Loader2 aria-hidden className="motion-safe:animate-spin" />}
        Check for updates
      </Button>
      <p role="status" aria-live="polite" className="text-sm empty:hidden">
        {running ? (
          'Checking your application emails…'
        ) : check?.ended === 'finished' ? (
          check.read === 0 && check.updates_waiting === 0 ? (
            'No new application emails.'
          ) : (
            <ApplicationCounts
              counts={{
                read: check.read,
                applied: check.updates_applied,
                waiting: check.updates_waiting,
                dropped: check.dropped,
              }}
            />
          )
        ) : check ? (
          (FAILED[check.ended ?? ''] ?? (stale ? FAILED.failed : ''))
        ) : (
          ''
        )}
      </p>
      {latest.isError && (
        <p role="alert" className="text-sm text-danger">
          The last check could not be loaded.
        </p>
      )}
      {refused && (
        <p role="alert" className="text-sm text-danger">
          {(start.error as ApiError).message}
        </p>
      )}
    </div>
  )
}
