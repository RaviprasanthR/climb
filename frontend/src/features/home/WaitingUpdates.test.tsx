import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { stubApi } from '@/test/api'
import { WaitingUpdates } from './WaitingUpdates'

const FUTURE = '2999-01-01T00:00:00Z'

function waiting(over: Record<string, unknown> = {}) {
  return {
    id: 'w1',
    platform: 'other',
    company: 'Initech',
    title: 'Backend Engineer',
    applied_on: null,
    change: 'waiting',
    event: 'interview',
    reason: 'no_job',
    job_id: null,
    candidates: [],
    undo_until: FUTURE,
    undone: false,
    received_at: '2026-11-27T10:00:00Z',
    sender: 'no-reply@icims.com',
    subject: 'Interview invitation',
    ...over,
  }
}

function renderIt(items: unknown[], count = items.length) {
  const calls = stubApi((call) => {
    if (call.path === '/mail/applications/notice') return { changed: 0, waiting: count }
    if (call.path === '/mail/applications') return { items }
    if (call.path.startsWith('/jobs?'))
      return {
        items: [
          { id: 'j1', title: 'Backend Engineer', role: 'Backend Engineer', company_name: 'Initech' },
          { id: 'j2', title: 'Data Engineer', role: 'Data Engineer', company_name: 'Acme' },
        ],
        next_cursor: null,
      }
    if (call.method === 'POST') return call.path.endsWith('/dismiss') ? new Response(null, { status: 204 }) : { job_id: 'j1' }
    return undefined
  })
  const { container } = render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <WaitingUpdates />
    </QueryClientProvider>,
  )
  return { calls, container }
}

afterEach(() => vi.unstubAllGlobals())

describe('WaitingUpdates', () => {
  it('test_US3_AS8_shows_nothing_while_no_email_waits', async () => {
    const { calls, container } = renderIt([], 0)
    await waitFor(() => expect(calls.length).toBeGreaterThan(0))
    expect(container).toBeEmptyDOMElement()
    expect(calls.some((c) => c.path === '/mail/applications')).toBe(false)
  })

  it('test_US5_AS1_each_waiting_email_shows_sender_subject_date_and_reason', async () => {
    renderIt([waiting()])

    const list = await screen.findByRole('region', { name: 'Emails waiting for you' })

    expect(within(list).getByText(/no-reply@icims\.com/)).toBeVisible()
    expect(within(list).getByText(/Interview invitation/)).toBeVisible()
    expect(within(list).getByText(/27 Nov/)).toBeVisible()
    expect(within(list).getByText(/No job in In pipeline matches/)).toBeVisible()
  })

  it('test_US3_AS8_two_possible_jobs_are_offered_as_buttons', async () => {
    const { calls } = renderIt([
      waiting({
        reason: 'two_jobs',
        event: 'rejected',
        candidates: [
          { id: 'j1', title: 'Backend Engineer' },
          { id: 'j2', title: 'Backend Engineer II' },
        ],
      }),
    ])

    await userEvent.click(await screen.findByRole('button', { name: 'This is the job: Backend Engineer II' }))

    await waitFor(() =>
      expect(calls).toContainEqual({
        method: 'POST',
        path: '/mail/applications/w1/resolve',
        body: { job_id: 'j2' },
      }),
    )
  })

  it('test_FR015_any_other_reason_lets_the_person_pick_a_job', async () => {
    const { calls } = renderIt([waiting()])

    const picker = await screen.findByRole('combobox', { name: 'Job for Interview invitation' })
    await screen.findByRole('option', { name: 'Acme, Data Engineer' })
    await userEvent.selectOptions(picker, 'j2')
    await userEvent.click(screen.getByRole('button', { name: 'This is the job' }))

    await waitFor(() =>
      expect(calls).toContainEqual({
        method: 'POST',
        path: '/mail/applications/w1/resolve',
        body: { job_id: 'j2' },
      }),
    )
  })

  it('test_FR015_add_as_new_is_only_for_an_application_or_a_rejection', async () => {
    const { calls } = renderIt([
      waiting({ id: 'a', event: 'interview', subject: 'An interview' }),
      waiting({ id: 'b', event: 'rejected', subject: 'A rejection' }),
    ])

    const add = await screen.findAllByRole('button', { name: 'Add as new' })
    expect(add).toHaveLength(1)
    await userEvent.click(add[0] as HTMLElement)

    await waitFor(() =>
      expect(calls).toContainEqual({
        method: 'POST',
        path: '/mail/applications/b/resolve',
        body: { add_as_new: true },
      }),
    )
  })

  it('test_FR015_dismiss_puts_the_email_away', async () => {
    const { calls } = renderIt([waiting()])

    await userEvent.click(await screen.findByRole('button', { name: 'Dismiss' }))

    await waitFor(() =>
      expect(calls.some((c) => c.method === 'POST' && c.path === '/mail/applications/w1/dismiss')).toBe(true),
    )
  })
})
