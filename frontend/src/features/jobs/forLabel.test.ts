import { describe, expect, it } from 'vitest'
import { messageRequest } from './connectionsApi'
import { forLabel } from './forLabel'

const base = {
  id: 'r1',
  contact: null,
  contact_name: 'Priya Rao',
  sent_on: '2026-12-01',
  status: 'accepted',
  accepted_on: '2026-12-03',
  messaged_on: null,
  closed_on: null,
  last_change_on: '2026-12-03',
  days_since_change: 0,
  undo_until: null,
  outreach_record_id: null,
  recipient_role: null,
  recipient_profile_link: null,
  note: null,
} as const

const job = {
  ...base,
  reason: 'job',
  job: { ref: 'job:j1', title: 'Backend Engineer', company: 'Acme' },
  source: null,
} as const
const post = {
  ...base,
  reason: 'post',
  job: null,
  source: { link: 'https://www.linkedin.com/posts/p-1', title: null, company: null },
  note: 'backend team, mentioned Go',
} as const
const posting = {
  ...base,
  reason: 'posting',
  job: null,
  source: {
    link: 'https://careers.globex.example/42',
    title: 'Backend Engineer',
    company: 'Globex',
  },
} as const

describe('forLabel', () => {
  it('test_FR012_SC004_says_what_each_kind_was_for', () => {
    expect(forLabel(job)).toBe('Backend Engineer at Acme')
    expect(forLabel(post)).toBe('Post by Priya Rao')
    expect(forLabel(posting)).toBe('Backend Engineer at Globex')
  })
})

describe('messageRequest', () => {
  it('test_US3_AS4_a_listed_job_message_is_as_before', () => {
    expect(messageRequest(job)).toBe(
      'Write a LinkedIn message to Priya Rao for Backend Engineer at Acme. They accepted my connection request.',
    )
  })

  it('test_FR013_a_post_message_uses_only_the_recorded_details_and_no_link', () => {
    const text = messageRequest(post)
    expect(text).toContain('Write a short LinkedIn message to Priya Rao')
    expect(text).toContain('post')
    expect(text).toContain('Use the note I saved on that request.')
    // the note is read by list_connections as data, never typed into the turn (topic check, FR-013)
    expect(text).not.toContain('backend team, mentioned Go')
    expect(text).not.toContain('http') // Mikasa could try to read a link; nothing is fetched
  })

  it('test_FR013_a_posting_message_names_the_title_and_company', () => {
    const text = messageRequest(posting)
    expect(text).toContain('Backend Engineer')
    expect(text).toContain('Globex')
    expect(text).not.toContain('http')
  })
})
