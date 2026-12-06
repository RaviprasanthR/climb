import type { components } from '@/api/schema'

export type Reading = components['schemas']['ApplicationOut']

/** "Initech, Backend Engineer": the application an email was about. */
export function readingName(r: Pick<Reading, 'company' | 'title'>): string {
  return `${r.company ?? 'A company'}, ${r.title ?? 'a role'}`
}

function when(value: string | null | undefined): string {
  if (!value) return ''
  return new Date(value).toLocaleDateString('en-GB', {
    day: 'numeric',
    month: 'short',
  })
}

/** What the email did, in plain words ("rejected", "interview on 3 Dec"). The words always show,
 * so the line never relies on colour. */
export function readingWhat(r: Reading): string {
  if (r.undone) return 'undone'
  switch (r.change) {
    case 'created':
      return r.event === 'rejected' ? 'rejected (added to In pipeline)' : 'added to In pipeline'
    case 'moved':
      return 'moved to In pipeline'
    case 'matched':
      return 'already in In pipeline'
    case 'left_for_person':
      return 'which job was it?'
    case 'waiting':
      return 'waiting for you'
    case 'outcome_set':
      return r.outcome ?? r.event ?? 'updated'
    case 'round_added':
      if (r.event === 'round_cleared') return 'round cleared, next round added'
      return r.interview_at ? `interview on ${when(r.interview_at)}` : 'interview'
    case 'round_updated':
      return r.interview_at ? `interview moved to ${when(r.interview_at)}` : 'interview updated'
    case 'recorded':
      if (r.reason === 'earlier_step') return 'an earlier step, nothing changed'
      if (r.event === 'interview') return 'interview reminder'
      return r.event === 'assessment' ? 'assessment' : 'under review'
    default:
      return r.change
  }
}

/** Only a change that touched the job can be undone; a recorded step and a waiting email changed
 * nothing. */
export function canUndoReading(r: Reading, now: Date = new Date()): boolean {
  return (
    ['created', 'moved', 'round_added', 'round_updated', 'outcome_set'].includes(r.change) &&
    !r.undone &&
    new Date(r.undo_until) > now
  )
}

/** The person's answers when an email was read wrong, in plain words (007 US4). */
export const ANSWER_WORDS: Record<string, string> = {
  not_job: 'Not a job email',
  applied: 'It was an application',
  under_review: 'It was under review',
  assessment: 'It was an assessment',
  interview: 'It was an interview',
  round_cleared: 'It was a cleared round',
  rejected: 'It was a rejection',
  offer: 'It was an offer',
  closed: 'It was closed',
}
