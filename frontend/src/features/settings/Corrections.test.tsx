import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { type Call, stubApi } from '@/test/api'
import { Corrections } from './Corrections'

let items: unknown[]
let calls: Call[]

function renderIt(list: unknown[]) {
  items = list
  calls = stubApi((call) => {
    if (call.method === 'GET') return items
    if (call.method === 'DELETE') {
      items = []
      return new Response(null, { status: 204 })
    }
    return undefined
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <Corrections />
    </QueryClientProvider>,
  )
}

afterEach(() => vi.unstubAllGlobals())

describe('Corrections (007 FR-019)', () => {
  it('lists each remembered correction in plain words with Remove', async () => {
    renderIt([
      { id: 'c1', sender: 'no-reply@icims.com', subject_shape: 'update on your application to <company>', answer: 'not_job', created_at: '2026-11-27T10:00:00Z' },
    ])
    expect(await screen.findByText(/no-reply@icims.com/)).toBeTruthy()
    expect(screen.getByText(/update on your application to <company>/)).toBeTruthy()
    expect(screen.getByText(/not a job email/i)).toBeTruthy()
  })

  it('Remove deletes it and the list is read again', async () => {
    renderIt([
      { id: 'c1', sender: 'a@b.co', subject_shape: 'next steps', answer: 'interview', created_at: '2026-11-27T10:00:00Z' },
    ])
    await userEvent.click(await screen.findByRole('button', { name: /remove/i }))
    expect(calls).toContainEqual({ method: 'DELETE', path: '/mail/corrections/c1', body: undefined })
    await waitFor(() => expect(screen.queryByText(/next steps/)).toBeNull())
  })

  it('shows nothing when no correction was made', async () => {
    renderIt([])
    await waitFor(() => expect(calls.length).toBe(1))
    expect(screen.queryByText(/remembered/i)).toBeNull()
  })
})
