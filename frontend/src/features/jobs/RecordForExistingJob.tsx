import { useState } from 'react'
import { useJobChoices } from '@/features/assistant/api'
import { RecordConnectionDialog } from './RecordConnectionDialog'

/** Pick a job from the list, then record the request as on that job's page (008: one place). */
export function RecordForExistingJob({
  today,
  onDone,
  onCancel,
}: {
  today: string
  onDone: () => void
  onCancel: () => void
}) {
  const jobs = useJobChoices(true)
  const [job, setJob] = useState('')
  return (
    <div className="space-y-3 rounded-lg bg-surface p-4">
      <label className="block space-y-1 text-sm">
        <span className="font-medium">Job</span>
        <select
          aria-label="Job"
          className="w-full rounded-md border border-muted-foreground bg-background px-3 py-1.5 text-sm"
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
      </label>
      {job ? (
        <RecordConnectionDialog
          key={job}
          jobId={job}
          today={today}
          onDone={onDone}
          onCancel={onCancel}
        />
      ) : (
        <button type="button" className="text-sm underline" onClick={onCancel}>
          Cancel
        </button>
      )}
    </div>
  )
}
