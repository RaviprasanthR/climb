import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, apiFetch } from '@/api/client'
import { ANSWER_WORDS, type Reading } from './updateLine'

/** "Not right?" on a line from email (007 US4): the person says it was not a job email, or what
 * it really was. The wrong change is undone, the right one applied, and the answer remembered for
 * that sender and subject shape (Settings lists it). */
export function CorrectReading({ reading }: { reading: Reading }) {
  const client = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const correct = useMutation({
    mutationFn: (answer: string) =>
      apiFetch(`/mail/applications/${reading.id}/correct`, { method: 'POST', json: { answer } }),
    onSuccess: () => {
      setError(null)
      for (const key of ['applications', 'applications-notice', 'jobs', 'job-updates', 'corrections'])
        void client.invalidateQueries({ queryKey: [key] })
    },
    onError: (e) =>
      setError(e instanceof ApiError ? e.message : 'That did not work. Please try again.'),
  })
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      <select
        aria-label="Correct this email"
        className="rounded-md border border-muted-foreground bg-background px-2 py-1 text-sm"
        value=""
        disabled={correct.isPending}
        onChange={(e) => e.target.value && correct.mutate(e.target.value)}
      >
        <option value="">Not right?</option>
        {Object.entries(ANSWER_WORDS).map(([answer, words]) => (
          <option key={answer} value={answer}>
            {words}
          </option>
        ))}
      </select>
      {error && (
        <span role="alert" className="text-danger">
          {error}
        </span>
      )}
    </span>
  )
}
