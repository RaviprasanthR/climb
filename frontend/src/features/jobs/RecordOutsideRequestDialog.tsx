import { Check, X } from 'lucide-react'
import { useState } from 'react'
import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/button'
import { useRecordOutside, useResolveOutside } from './connectionsApi'

const INPUT = 'w-full rounded-md border border-muted-foreground bg-background px-3 py-1.5 text-sm'

/** Records a LinkedIn connection request the person sent because of a post, or for a job posting
 * outside the list (008 US1, US2). Nothing is sent, and no job, company or contact is added. With
 * `acceptance` it settles an acceptance email instead: the name and profile link come from it. */
export function RecordOutsideRequestDialog({
  today,
  onDone,
  onCancel,
  acceptance,
}: {
  today: string
  onDone: () => void
  onCancel: () => void
  acceptance?: { id: string; name: string }
}) {
  const record = useRecordOutside()
  const resolve = useResolveOutside(acceptance?.id ?? '')
  const save = acceptance ? resolve : record
  const [reason, setReason] = useState<'post' | 'posting'>('post')
  const [link, setLink] = useState('')
  const [name, setName] = useState('')
  const [title, setTitle] = useState('')
  const [company, setCompany] = useState('')
  const [role, setRole] = useState('')
  const [profile, setProfile] = useState('')
  const [note, setNote] = useState('')
  const [sentOn, setSentOn] = useState(today)

  const posting = reason === 'posting'
  const ready =
    Boolean(link.trim()) &&
    (acceptance !== undefined || Boolean(name.trim())) &&
    (!posting || (Boolean(title.trim()) && Boolean(company.trim()))) &&
    (acceptance !== undefined || Boolean(sentOn))

  const submit = () => {
    const body = {
      reason,
      source_link: link.trim(),
      ...(posting && { source_title: title.trim() }),
      ...((posting || company.trim()) && { source_company: company.trim() }),
      ...(role.trim() && { recipient_role: role.trim() }),
      ...(profile.trim() && { recipient_profile_link: profile.trim() }),
      ...(note.trim() && { note: note.trim() }),
    }
    if (acceptance) resolve.mutate(body, { onSuccess: onDone })
    else
      record.mutate(
        { ...body, recipient_name: name.trim(), sent_on: sentOn },
        { onSuccess: onDone },
      )
  }

  const failure = save.error instanceof ApiError ? save.error : null

  return (
    <form
      aria-label="Record a connection request"
      className="space-y-3 rounded-lg bg-surface p-4"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <p className="font-medium">
        {acceptance ? `Record ${acceptance.name}'s acceptance` : 'Record a connection request'}
      </p>
      <p className="text-sm text-muted-small">
        You sent it on LinkedIn yourself; Climb only keeps track of it. No job is added.
      </p>
      <fieldset className="flex gap-4 text-sm">
        <legend className="sr-only">What was it for?</legend>
        <label className="flex items-center gap-1">
          <input
            type="radio"
            name="reason"
            checked={reason === 'post'}
            onChange={() => setReason('post')}
          />
          A LinkedIn post
        </label>
        <label className="flex items-center gap-1">
          <input
            type="radio"
            name="reason"
            checked={reason === 'posting'}
            onChange={() => setReason('posting')}
          />
          A job posting
        </label>
      </fieldset>
      <label className="block space-y-1 text-sm">
        <span>{posting ? 'Posting link' : 'Post link'}</span>
        <input className={INPUT} value={link} onChange={(e) => setLink(e.target.value)} />
      </label>
      {posting && (
        <label className="block space-y-1 text-sm">
          <span>Job title</span>
          <input className={INPUT} value={title} onChange={(e) => setTitle(e.target.value)} />
        </label>
      )}
      <label className="block space-y-1 text-sm">
        <span>{posting ? 'Company' : 'Company (optional)'}</span>
        <input className={INPUT} value={company} onChange={(e) => setCompany(e.target.value)} />
      </label>
      {!acceptance && (
        <label className="block space-y-1 text-sm">
          <span>Name</span>
          <input className={INPUT} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
      )}
      <label className="block space-y-1 text-sm">
        <span>Role (optional)</span>
        <input className={INPUT} value={role} onChange={(e) => setRole(e.target.value)} />
      </label>
      {!acceptance && (
        <label className="block space-y-1 text-sm">
          <span>LinkedIn profile link (optional)</span>
          <input className={INPUT} value={profile} onChange={(e) => setProfile(e.target.value)} />
        </label>
      )}
      <label className="block space-y-1 text-sm">
        <span>Note (optional)</span>
        <textarea
          className={INPUT}
          rows={4}
          maxLength={5000}
          value={note}
          onChange={(e) => setNote(e.target.value)}
        />
      </label>
      {!acceptance && (
        <label className="block space-y-1 text-sm">
          <span>Sent on</span>
          <input
            type="date"
            className={INPUT}
            max={today}
            value={sentOn}
            onChange={(e) => setSentOn(e.target.value)}
          />
        </label>
      )}
      {save.isError && (
        <p role="alert" className="text-sm text-danger">
          {failure ? failure.message : 'That did not work. Please try again.'}
        </p>
      )}
      <div className="flex gap-2">
        <Button
          type="submit"
          size="sm"
          aria-label="Record"
          title="Record"
          disabled={!ready || save.isPending}
        >
          <Check aria-hidden="true" />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label="Cancel"
          title="Cancel"
          onClick={onCancel}
        >
          <X aria-hidden="true" />
        </Button>
      </div>
    </form>
  )
}
