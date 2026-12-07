import { useState } from 'react'
import { Link } from 'react-router'
import { safeHttpUrl } from '@/lib/safeUrl'
import { Button } from '@/components/ui/button'
import { AttachToJob } from '@/features/jobs/AttachToJob'
import { ConnectionActions } from '@/features/jobs/ConnectionActions'
import {
  type Connection,
  localToday,
  STATUS_LABEL,
  useAllConnections,
} from '@/features/jobs/connectionsApi'
import { forLabel, KIND_LABEL } from '@/features/jobs/forLabel'
import { RecordForExistingJob } from '@/features/jobs/RecordForExistingJob'
import { RecordOutsideRequestDialog } from '@/features/jobs/RecordOutsideRequestDialog'
import { formatDay } from './api'

const COLUMNS = ['Person', 'Role', 'For', 'Sent', 'Status', 'Days since last change'] as const
const STATUSES = Object.keys(STATUS_LABEL) as Connection['status'][]
const KINDS = Object.keys(KIND_LABEL) as Connection['reason'][]

function Person({ item }: { item: Connection }) {
  const name = item.contact?.name ?? item.contact_name
  const profile = item.contact?.linkedin_url ?? item.recipient_profile_link
  const href = profile ? safeHttpUrl(profile) : undefined
  if (!href) return <span className="font-medium">{name}</span>
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      className="font-medium text-link underline"
    >
      {name}
    </a>
  )
}

/** What the request was for: the listed job, or the post or posting as a link (008 FR-015). */
function For({ item }: { item: Connection }) {
  if (item.job)
    return (
      <>
        <Link to={`/jobs/${item.job.ref.replace(/^job:/, '')}`} className="text-link underline">
          {item.job.title}
        </Link>{' '}
        <span>at {item.job.company}</span>
      </>
    )
  const href = item.source ? safeHttpUrl(item.source.link) : undefined
  const label = forLabel(item)
  if (!href) return <span>{label}</span>
  return (
    <a href={href} target="_blank" rel="noreferrer noopener" className="text-link underline">
      {label}
    </a>
  )
}

/** Every LinkedIn connection request recorded, across jobs, newest first (005 FR-018). Names come
 * from the person's own contacts; a deleted contact keeps the name it had (FR-020). */
export function ConnectionsTab() {
  const [status, setStatus] = useState<Connection['status'] | ''>('')
  const [kind, setKind] = useState<Connection['reason'] | ''>('')
  const [recording, setRecording] = useState<'' | 'existing' | 'new'>('')
  const connections = useAllConnections(status, kind)
  const [now] = useState(() => Date.now()) // Undo shows while it lasts at page load
  const items = connections.data ?? []

  let body
  if (connections.isPending) body = <p>Loading…</p>
  else if (connections.isError) body = <p role="alert">Could not load your connection requests.</p>
  else if (items.length === 0)
    body = (
      <p className="text-muted-small">
        {status || kind ? 'No connection requests match.' : 'No connection requests recorded yet.'}
      </p>
    )
  else
    body = (
      <div className="ht-table-scroll overflow-x-auto md:rounded-lg md:bg-surface">
        <table
          role="table"
          aria-label="Connection requests"
          className="ht-table-cards w-full text-left text-sm"
        >
          <thead role="rowgroup" className="ht-thead">
            <tr role="row">
              {COLUMNS.map((name) => (
                <th role="columnheader" key={name} scope="col" className="px-3 py-3">
                  {name}
                </th>
              ))}
              <th role="columnheader" scope="col" aria-label="Actions" className="px-3 py-2" />
            </tr>
          </thead>
          <tbody role="rowgroup">
            {items.map((item) => (
              <tr role="row" key={item.id} className="ht-row border-t border-divider align-top">
                <td role="cell" className="px-3 py-2">
                  <Person item={item} />
                </td>
                <td role="cell" data-label="Role" className="px-3 py-2">
                  {item.contact?.role ?? item.recipient_role ?? ''}
                </td>
                <td role="cell" data-label="For" className="px-3 py-2">
                  <For item={item} />
                </td>
                <td role="cell" data-label="Sent" className="px-3 py-2">
                  <span className="ht-figure">{formatDay(item.sent_on)}</span>
                </td>
                <td role="cell" data-label="Status" className="px-3 py-2">
                  {STATUS_LABEL[item.status]}
                </td>
                <td role="cell" data-label="Days since last change" className="px-3 py-2">
                  <span className="ht-figure" title={`Last change ${item.last_change_on}`}>
                    {item.days_since_change}
                  </span>
                </td>
                <td role="cell" className="px-3 py-2">
                  <ConnectionActions item={item} now={now} />
                  {item.job === null && <AttachToJob item={item} />}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    )

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-4">
        <label className="flex items-center gap-2 text-sm">
          Status
          <select
            aria-label="Status"
            className="rounded-lg border border-slate bg-background px-2 py-1 text-sm"
            value={status}
            onChange={(e) => setStatus(e.target.value as Connection['status'] | '')}
          >
            <option value="">All</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm">
          Kind
          <select
            aria-label="Kind"
            className="rounded-lg border border-slate bg-background px-2 py-1 text-sm"
            value={kind}
            onChange={(e) => setKind(e.target.value as Connection['reason'] | '')}
          >
            <option value="">All</option>
            {KINDS.map((k) => (
              <option key={k} value={k}>
                {KIND_LABEL[k]}
              </option>
            ))}
          </select>
        </label>
        {!recording && (
          <>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setRecording('existing')}
            >
              Record for an existing job
            </Button>
            <Button type="button" size="sm" variant="outline" onClick={() => setRecording('new')}>
              Record for a post or new posting
            </Button>
          </>
        )}
      </div>
      {recording === 'existing' && (
        <RecordForExistingJob
          today={localToday()}
          onDone={() => setRecording('')}
          onCancel={() => setRecording('')}
        />
      )}
      {recording === 'new' && (
        <RecordOutsideRequestDialog
          today={localToday()}
          onDone={() => setRecording('')}
          onCancel={() => setRecording('')}
        />
      )}
      {body}
    </div>
  )
}
