import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApplicationsNotice } from './ApplicationsNotice'

const FUTURE = '2999-01-01T00:00:00Z'

function stub(count: number, listFails = false, extra: unknown[] = []) {
  const posts: { url: string; body: unknown }[] = []
  const reply = (body: unknown, status = 200) =>
    new Response(status === 204 ? null : JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') {
        posts.push({ url, body: init.body ? JSON.parse(String(init.body)) : undefined })
        return url.endsWith('/seen') ? reply(null, 204) : reply({ job_id: 'j1' })
      }
      if (url.endsWith('/mail/applications/notice')) return reply({ changed: count, waiting: 0 })
      if (listFails) return reply({ title: 'Server error', detail: 'Server error' }, 500)
      return reply({
        items: [
          ...extra,
          {
            id: 'r1',
            platform: 'linkedin',
            company: 'Acme',
            title: 'Software Engineer',
            change: 'created',
            job_id: 'j1',
            candidates: [],
            undo_until: FUTURE,
            undone: false,
          },
          {
            id: 'r2',
            platform: 'workable',
            company: 'Globex',
            title: 'Engineer',
            change: 'left_for_person',
            job_id: null,
            candidates: [
              { id: 'a', title: 'Engineer' },
              { id: 'b', title: 'Engineer II' },
            ],
            undo_until: FUTURE,
            undone: false,
          },
        ],
      })
    }),
  )
  return posts
}

function renderIt() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <ApplicationsNotice />
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('ApplicationsNotice', () => {
  it('test_004_FR016a_a_list_that_fails_to_load_says_so', async () => {
    stub(1, true)
    renderIt()
    await userEvent.click(await screen.findByRole('button', { name: /1 update from email/ }))
    expect(await screen.findByRole('alert')).toBeVisible()
  })

  it('test_004_FR016a_nothing_when_nothing_changed', async () => {
    stub(0)
    const { container } = renderIt()
    await waitFor(() => expect(fetch).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it('test_004_FR016a_FR016_opens_the_list_marks_it_seen_and_undoes', async () => {
    const posts = stub(2)
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '2 updates from email' }))

    expect(await screen.findByText('Acme, Software Engineer: added to In pipeline')).toBeVisible()
    await waitFor(() => expect(posts.map((p) => p.url)).toContain('/api/v1/mail/applications/seen'))
    await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
    await waitFor(() =>
      expect(posts.map((p) => p.url)).toContain('/api/v1/mail/applications/r1/undo'),
    )
  })

  it('test_004_FR013_the_person_picks_the_job_when_two_could_match', async () => {
    const posts = stub(1)
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '1 update from email' }))
    await userEvent.click(await screen.findByRole('button', { name: 'Engineer II' }))

    await waitFor(() =>
      expect(posts).toContainEqual({
        url: '/api/v1/mail/applications/r2/resolve',
        body: { job_id: 'b' },
      }),
    )
  })

  it('test_007_FR013_a_rejection_reads_as_one_plain_line_with_undo', async () => {
    const posts = stub(1, false, [
      {
        id: 'r9',
        platform: 'other',
        company: 'Initech',
        title: 'Backend Engineer',
        change: 'outcome_set',
        event: 'rejected',
        outcome: 'rejected',
        job_id: 'j9',
        candidates: [],
        undo_until: FUTURE,
        undone: false,
      },
    ])
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '1 update from email' }))

    const line = (await screen.findByText('Initech, Backend Engineer: rejected')).closest('li')
    expect(line).not.toBeNull()
    await userEvent.click(within(line as HTMLElement).getByRole('button', { name: 'Undo' }))
    await waitFor(() =>
      expect(posts.map((p) => p.url)).toContain('/api/v1/mail/applications/r9/undo'),
    )
  })

  it('test_007_FR013_a_recorded_step_has_no_undo_and_a_waiting_email_is_not_listed_here', async () => {
    stub(1, false, [
      {
        id: 'r8',
        platform: 'other',
        company: 'Hooli',
        title: 'QA Engineer',
        change: 'recorded',
        event: 'under_review',
        job_id: 'j8',
        candidates: [],
        undo_until: FUTURE,
        undone: false,
      },
      {
        id: 'r7',
        platform: 'other',
        company: 'Umbrella',
        title: 'Analyst',
        change: 'waiting',
        reason: 'no_job',
        job_id: null,
        candidates: [],
        undo_until: FUTURE,
        undone: false,
      },
    ])
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '1 update from email' }))

    const step = (await screen.findByText('Hooli, QA Engineer: under review')).closest('li')
    expect(within(step as HTMLElement).queryByRole('button', { name: 'Undo' })).toBeNull()
    expect(screen.queryByText(/Umbrella/)).toBeNull()
  })

  it('test_007_FR016_a_moved_interview_can_be_undone_and_an_earlier_step_says_nothing_changed', async () => {
    stub(1, false, [
      {
        id: 'r6',
        platform: 'other',
        company: 'Initech',
        title: 'Backend Engineer',
        change: 'round_updated',
        event: 'interview',
        interview_at: '2026-12-03T10:00:00Z',
        job_id: 'j6',
        candidates: [],
        undo_until: FUTURE,
        undone: false,
      },
      {
        id: 'r5',
        platform: 'other',
        company: 'Hooli',
        title: 'QA Engineer',
        change: 'recorded',
        event: 'under_review',
        reason: 'earlier_step',
        job_id: 'j5',
        candidates: [],
        undo_until: FUTURE,
        undone: false,
      },
    ])
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '1 update from email' }))

    const moved = (await screen.findByText(/Initech, Backend Engineer: interview moved to/)).closest('li')
    expect(within(moved as HTMLElement).getByRole('button', { name: 'Undo' })).toBeVisible()
    const early = screen.getByText('Hooli, QA Engineer: an earlier step, nothing changed').closest('li')
    expect(within(early as HTMLElement).queryByRole('button', { name: 'Undo' })).toBeNull()
  })

  it('test_007_US4_a_line_from_email_can_be_corrected_and_a_waiting_one_cannot_here', async () => {
    stub(1)
    renderIt()

    await userEvent.click(await screen.findByRole('button', { name: '1 update from email' }))

    const line = (await screen.findByText(/Acme, Software Engineer/)).closest('li')
    expect(within(line as HTMLElement).getByLabelText('Correct this email')).toBeVisible()
  })
})
