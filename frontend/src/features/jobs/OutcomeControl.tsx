import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { formatDay, type JobDetail } from '@/features/explore/api'
import { OUTCOME_LABEL, type Outcome, useOutcome } from './outcome'

/** How the application ended, set by hand (007 Q1): shown for a job in the pipeline. An email can
 * set it too, and either way it can be cleared here. */
export function OutcomeControl({ job }: { job: JobDetail }) {
  const { set, clear } = useOutcome(job.id)
  if (job.state !== 'applied' && job.state !== 'inquired') return null
  const failed = set.error ?? clear.error
  const message =
    failed instanceof ApiError
      ? failed.message
      : failed
        ? 'That did not work. Please try again.'
        : null
  return (
    <section aria-label="Outcome" className="flex flex-wrap items-center gap-2 text-sm">
      {job.outcome ? (
        <>
          <span>
            Outcome: <strong>{OUTCOME_LABEL[job.outcome]}</strong>
            {job.outcome_on ? ` on ${formatDay(job.outcome_on)}` : ''}
          </span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={clear.isPending}
            onClick={() => clear.mutate()}
          >
            Clear outcome
          </Button>
        </>
      ) : (
        <>
          <span>How did it end?</span>
          {(Object.keys(OUTCOME_LABEL) as Outcome[]).map((outcome) => (
            <Button
              key={outcome}
              type="button"
              size="sm"
              variant="outline"
              disabled={set.isPending}
              onClick={() => set.mutate(outcome)}
            >
              {OUTCOME_LABEL[outcome]}
            </Button>
          ))}
        </>
      )}
      {message && (
        <span role="alert" className="text-danger">
          {message}
        </span>
      )}
    </section>
  )
}
