import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { problem, stubApi } from '@/test/api'
import { RecordOutsideRequestDialog } from './RecordOutsideRequestDialog'

const DONE = { id: 'r1', reason: 'post', status: 'pending' }

function renderIt(answer: unknown = DONE, acceptance?: { id: string; name: string }) {
  const onDone = vi.fn()
  const calls = stubApi((call) => (call.method === 'POST' ? answer : undefined))
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <RecordOutsideRequestDialog
        today="2026-12-07"
        onDone={onDone}
        onCancel={() => {}}
        acceptance={acceptance}
      />
    </QueryClientProvider>,
  )
  return { posts: () => calls.filter((c) => c.method === 'POST'), onDone }
}

afterEach(() => vi.unstubAllGlobals())

describe('RecordOutsideRequestDialog', () => {
  it('test_US1_AS1_records_a_post_request_dated_today', async () => {
    const { posts, onDone } = renderIt()
    await userEvent.type(screen.getByLabelText('Post link'), 'https://www.linkedin.com/posts/p-1')
    await userEvent.type(screen.getByLabelText('Name'), 'Priya Rao')
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    await waitFor(() => expect(onDone).toHaveBeenCalled())
    expect(posts()[0]).toMatchObject({
      path: '/connections',
      body: {
        reason: 'post',
        source_link: 'https://www.linkedin.com/posts/p-1',
        recipient_name: 'Priya Rao',
        sent_on: '2026-12-07',
      },
    })
  })

  it('test_US1_AS2_optional_details_are_sent_only_when_filled', async () => {
    const { posts } = renderIt()
    await userEvent.type(screen.getByLabelText('Post link'), 'https://www.linkedin.com/posts/p-1')
    await userEvent.type(screen.getByLabelText('Name'), 'Priya Rao')
    await userEvent.type(screen.getByLabelText('Role (optional)'), 'Engineering Manager')
    await userEvent.type(screen.getByLabelText('Note (optional)'), 'backend team')
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(posts()[0]?.body).toMatchObject({
      recipient_role: 'Engineering Manager',
      note: 'backend team',
    })
    expect(posts()[0]?.body).not.toHaveProperty('source_company')
  })

  it('test_FR006_the_date_cannot_be_in_the_future', () => {
    renderIt()
    expect(screen.getByLabelText('Sent on')).toHaveAttribute('max', '2026-12-07')
  })

  it('test_US2_AS2_a_posting_needs_title_and_company_before_it_can_be_recorded', async () => {
    renderIt()
    await userEvent.click(screen.getByRole('radio', { name: 'A job posting' }))
    await userEvent.type(screen.getByLabelText('Posting link'), 'https://careers.globex.example/42')
    await userEvent.type(screen.getByLabelText('Name'), 'Sam Lee')
    const record = screen.getByRole('button', { name: 'Record' })
    expect(record).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Job title'), 'Backend Engineer')
    expect(record).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Company'), 'Globex')
    expect(record).toBeEnabled()
  })

  it('test_US2_AS1_a_posting_is_sent_with_title_and_company', async () => {
    const { posts } = renderIt()
    await userEvent.click(screen.getByRole('radio', { name: 'A job posting' }))
    await userEvent.type(screen.getByLabelText('Posting link'), 'https://careers.globex.example/42')
    await userEvent.type(screen.getByLabelText('Name'), 'Sam Lee')
    await userEvent.type(screen.getByLabelText('Job title'), 'Backend Engineer')
    await userEvent.type(screen.getByLabelText('Company'), 'Globex')
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(posts()[0]?.body).toMatchObject({
      reason: 'posting',
      source_title: 'Backend Engineer',
      source_company: 'Globex',
    })
  })

  it('test_FR005_a_refusal_is_shown_in_plain_words', async () => {
    renderIt(problem(409, 'That request is already recorded.', { reason: 'already_recorded' }))
    await userEvent.type(screen.getByLabelText('Post link'), 'https://www.linkedin.com/posts/p-1')
    await userEvent.type(screen.getByLabelText('Name'), 'Priya Rao')
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('already recorded')
  })

  it('test_US5_AS2_from_an_acceptance_the_name_and_date_come_from_the_email', async () => {
    const { posts } = renderIt(DONE, { id: 'a1', name: 'Sam Lee' })
    expect(screen.queryByLabelText('Name')).toBeNull()
    expect(screen.queryByLabelText('Sent on')).toBeNull()
    await userEvent.type(screen.getByLabelText('Post link'), 'https://www.linkedin.com/posts/p-1')
    await userEvent.click(screen.getByRole('button', { name: 'Record' }))
    await waitFor(() => expect(posts()).toHaveLength(1))
    expect(posts()[0]).toMatchObject({
      path: '/connections/acceptances/a1/resolve',
      body: { outside: { reason: 'post', source_link: 'https://www.linkedin.com/posts/p-1' } },
    })
  })
})
