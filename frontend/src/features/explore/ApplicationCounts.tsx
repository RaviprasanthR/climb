import { Fragment, type ReactNode } from 'react'

export type Counts = { read: number; applied: number; waiting: number; dropped: number }

/** The pieces of "12 emails: 3 updated jobs, 1 waits for you, 8 not about your applications".
 * Nothing is listed for a count of zero; the waiting count links to the waiting list (007 US5). */
export function countParts({ applied, waiting, dropped }: Counts): ReactNode[] {
  const parts: ReactNode[] = []
  if (applied > 0) parts.push(`${applied} updated ${applied === 1 ? 'job' : 'jobs'}`)
  if (waiting > 0)
    parts.push(
      <a key="waiting" href="/#waiting-updates" className="text-link underline">
        {waiting} {waiting === 1 ? 'waits' : 'wait'} for you
      </a>,
    )
  if (dropped > 0) parts.push(`${dropped} not about your applications`)
  return parts
}

export function ApplicationCounts({ counts }: { counts: Counts }) {
  const parts = countParts(counts)
  if (parts.length === 0) return <>{`${counts.read} emails read, nothing changed.`}</>
  return (
    <>
      {counts.read} {counts.read === 1 ? 'email' : 'emails'}:{' '}
      {parts.map((part, index) => (
        <Fragment key={index}>
          {index > 0 && ', '}
          {part}
        </Fragment>
      ))}
      .
    </>
  )
}
