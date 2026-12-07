import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { PREPARE_EVENT } from '@/features/assistant/prepared'
import { stubApi } from '@/test/api'
import { ConnectionsTab } from './ConnectionsTab'

const row = (over: Record<string, unknown> = {}) => ({
  id: 'r1',
  reason: 'job',
  source: null,
  recipient_role: null,
  recipient_profile_link: null,
  note: null,
  job: { ref: 'job:j1', title: 'Backend Engineer', company: 'Acme' },
  contact: {
    ref: 'contact:c1',
    name: 'Priya Rao',
    role: 'Engineering Manager',
    linkedin_url: 'https://www.linkedin.com/in/priya-rao',
  },
  contact_name: 'Priya Rao',
  sent_on: '2026-11-20',
  status: 'pending',
  accepted_on: null,
  messaged_on: null,
  closed_on: null,
  last_change_on: '2026-11-20',
  days_since_change: 14,
  undo_until: null,
  outreach_record_id: 'o1',
  ...over,
})

function renderIt(items: unknown[]) {
  const calls = stubApi((call) => {
    if (call.method === 'GET' && call.path.startsWith('/connections')) {
      const status = new URL(`http://x${call.path}`).searchParams.get('status')
      return items.filter((i) => !status || (i as { status: string }).status === status)
    }
    if (call.method === 'POST') return row()
    if (call.path.startsWith('/jobs?list=')) {
      return {
        items: [{ id: 'j9', title: 'Platform Engineer', company_name: 'Globex' }],
        next_cursor: null,
      }
    }
    return undefined
  })
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <ConnectionsTab />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return calls
}

afterEach(() => vi.unstubAllGlobals())

describe('ConnectionsTab', () => {
  it('test_US4_AS1_lists_each_request_with_its_columns_and_links', async () => {
    renderIt([row()])
    const table = await screen.findByRole('table', { name: 'Connection requests' })
    const headers = within(table)
      .getAllByRole('columnheader')
      .map((h) => h.textContent)
    expect(headers.slice(0, 6)).toEqual([
      'Person',
      'Role',
      'For',
      'Sent',
      'Status',
      'Days since last change',
    ])
    expect(within(table).getByRole('link', { name: 'Priya Rao' })).toHaveAttribute(
      'href',
      'https://www.linkedin.com/in/priya-rao',
    )
    expect(within(table).getByRole('link', { name: 'Backend Engineer' })).toHaveAttribute(
      'href',
      '/jobs/j1',
    )
    expect(within(table).getByText('Engineering Manager')).toBeVisible()
    expect(within(table).getByText('at Acme')).toBeVisible()
    expect(within(table).getByText('Pending')).toBeVisible()
    expect(within(table).getByText('14')).toBeVisible()
  })

  it('test_FR020_a_deleted_contact_shows_the_stored_name_without_a_link', async () => {
    renderIt([row({ contact: null, contact_name: 'Asha Iyer' })])
    expect(await screen.findByText('Asha Iyer')).toBeVisible()
    expect(screen.queryByRole('link', { name: 'Asha Iyer' })).toBeNull()
  })

  it('test_US4_AS2_the_status_filter_asks_for_only_that_status', async () => {
    const calls = renderIt([
      row(),
      row({ id: 'r2', status: 'gave_up', contact: null, contact_name: 'Ben' }),
    ])
    await screen.findByText('Priya Rao')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Status' }), 'pending')
    await waitFor(() =>
      expect(calls.some((c) => c.path === '/connections?status=pending')).toBe(true),
    )
    await waitFor(() => expect(screen.queryByText('Ben')).toBeNull())
  })

  it('test_FR018_row_actions_change_the_status_as_on_the_job_page', async () => {
    const calls = renderIt([row()])
    await userEvent.click(await screen.findByRole('button', { name: 'Accepted' }))
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'POST')).toEqual({
        method: 'POST',
        path: '/connections/r1/status',
        body: { status: 'accepted' },
      }),
    )
  })

  it('test_FR018_an_accepted_request_offers_to_write_the_message', async () => {
    renderIt([row({ status: 'accepted', accepted_on: '2026-12-01' })])
    const heard: CustomEvent[] = []
    window.addEventListener(PREPARE_EVENT, (e) => heard.push(e as CustomEvent), { once: true })
    await userEvent.click(await screen.findByRole('button', { name: 'Write the message' }))
    expect(heard[0]?.detail.text).toMatch(
      /LinkedIn message to Priya Rao for Backend Engineer at Acme/,
    )
  })

  it('test_US4_AS1_a_post_and_a_posting_row_say_what_they_were_for_with_a_link', async () => {
    renderIt([
      row({
        id: 'p1',
        reason: 'post',
        job: null,
        contact: null,
        contact_name: 'Priya Rao',
        source: { link: 'https://www.linkedin.com/posts/p-1', title: null, company: null },
        recipient_role: 'Engineering Manager',
        outreach_record_id: null,
      }),
      row({
        id: 'p2',
        reason: 'posting',
        job: null,
        contact: null,
        contact_name: 'Sam Lee',
        source: {
          link: 'https://careers.globex.example/42',
          title: 'Backend Engineer',
          company: 'Globex',
        },
        outreach_record_id: null,
      }),
    ])
    const post = await screen.findByRole('link', { name: 'Post by Priya Rao' })
    expect(post).toHaveAttribute('href', 'https://www.linkedin.com/posts/p-1')
    expect(screen.getByRole('link', { name: 'Backend Engineer at Globex' })).toHaveAttribute(
      'href',
      'https://careers.globex.example/42',
    )
    expect(screen.getByText('Engineering Manager')).toBeVisible()
  })

  it('test_US4_AS2_the_kind_filter_asks_for_only_that_kind', async () => {
    const calls = renderIt([row()])
    await screen.findByText('Priya Rao')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Kind' }), 'post')
    await waitFor(() => expect(calls.some((c) => c.path === '/connections?kind=post')).toBe(true))
  })

  it('test_US1_the_record_button_opens_the_dialog', async () => {
    renderIt([])
    await userEvent.click(
      await screen.findByRole('button', { name: 'Record for a post or new posting' }),
    )
    expect(screen.getByRole('form', { name: 'Record a connection request' })).toBeVisible()
    expect(screen.getByRole('radio', { name: 'A LinkedIn post' })).toBeChecked()
  })

  it('test_US3_AS5_an_accepted_request_without_a_job_is_marked_messaged_by_the_person', async () => {
    const calls = renderIt([
      row({
        status: 'accepted',
        accepted_on: '2026-12-01',
        reason: 'post',
        job: null,
        contact: null,
        source: { link: 'https://www.linkedin.com/posts/p-1', title: null, company: null },
        outreach_record_id: null,
      }),
    ])
    await userEvent.click(await screen.findByRole('button', { name: 'I sent the message' }))
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'POST')).toEqual({
        method: 'POST',
        path: '/connections/r1/status',
        body: { status: 'messaged' },
      }),
    )
  })

  it('test_FR018_a_listed_job_request_has_no_i_sent_the_message_button', async () => {
    renderIt([row({ status: 'accepted', accepted_on: '2026-12-01' })])
    await screen.findByRole('button', { name: 'Write the message' })
    expect(screen.queryByRole('button', { name: 'I sent the message' })).toBeNull()
  })

  it('test_US6_AS1_a_post_request_can_be_attached_to_a_job_and_a_listed_one_cannot', async () => {
    const calls = renderIt([
      row({
        id: 'p1',
        reason: 'post',
        job: null,
        contact: null,
        contact_name: 'Priya Rao',
        source: { link: 'https://www.linkedin.com/posts/p-1', title: null, company: null },
        outreach_record_id: null,
      }),
      row({ id: 'l1', contact_name: 'Dana Fernandes', contact: null }),
    ])
    const buttons = await screen.findAllByRole('button', { name: 'Attach to a job' })
    expect(buttons).toHaveLength(1) // only the request without a job
    await userEvent.click(screen.getByRole('button', { name: 'Attach to a job' }))
    await userEvent.selectOptions(
      await screen.findByRole('combobox', { name: 'Job for Priya Rao' }),
      'j9',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Attach' }))
    await waitFor(() =>
      expect(calls.find((c) => c.method === 'POST')).toEqual({
        method: 'POST',
        path: '/connections/p1/attach',
        body: { job_ref: 'job:j9' },
      }),
    )
  })

  it('test_US1_a_request_can_be_recorded_for_an_existing_job_from_the_tab', async () => {
    renderIt([])
    await userEvent.click(await screen.findByRole('button', { name: 'Record for an existing job' }))
    expect(screen.queryByRole('form', { name: 'Record a connection request' })).toBeNull()
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Job' }), 'j9')
    expect(await screen.findByRole('form', { name: 'Record a connection request' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Record' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('form', { name: 'Record a connection request' })).toBeNull()
  })

  it('test_US4_shows_an_empty_state', async () => {
    renderIt([])
    expect(await screen.findByText('No connection requests recorded yet.')).toBeVisible()
  })
})
