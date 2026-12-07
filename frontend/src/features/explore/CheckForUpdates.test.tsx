import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { type Call, problem, stubApi } from '@/test/api'
import { CheckForUpdates } from './CheckForUpdates'

const DONE = {
  search_run_id: 'r1',
  scope: 'updates',
  started_at: '2026-11-27T10:00:00Z',
  ended: 'finished',
  listed: 5,
  read: 4,
  dropped: 1,
  updates_applied: 3,
  updates_waiting: 1,
}

function renderIt(options: { state?: string; latest?: unknown; start?: () => unknown } = {}) {
  let latest = options.latest === undefined ? null : options.latest
  const calls: Call[] = stubApi((call) => {
    if (call.path === '/mail/connection') return { state: options.state ?? 'connected' }
    if (call.path === '/mail/checks/latest?scope=updates') return latest
    if (call.method === 'POST' && call.path === '/mail/checks') {
      const answer = options.start?.() ?? { search_run_id: 'r2' }
      if (!(answer instanceof Response))
        latest = { ...DONE, search_run_id: 'r2', ended: null, started_at: new Date().toISOString() }
      return answer
    }
    return undefined
  })
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <CheckForUpdates />
    </QueryClientProvider>,
  )
  return calls
}

afterEach(() => vi.unstubAllGlobals())

describe('CheckForUpdates (007 US6)', () => {
  it('starts an updates check and shows it running', async () => {
    const calls = renderIt()
    await userEvent.click(await screen.findByRole('button', { name: 'Check for updates' }))
    expect(calls).toContainEqual({
      method: 'POST',
      path: '/mail/checks',
      body: { scope: 'updates' },
    })
    expect((await screen.findByRole('status')).textContent).toMatch(
      /Checking your application emails/,
    )
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Check for updates' })).toBeDisabled(),
    )
  })

  it('a second press shows the check that runs and starts nothing new', async () => {
    renderIt({
      latest: { ...DONE, ended: null, started_at: new Date().toISOString() },
      start: () => problem(409, 'Conflict', { reason: 'check_running', search_run_id: 'r1' }),
    })
    expect((await screen.findByRole('status')).textContent).toMatch(
      /Checking your application emails/,
    )
    expect(screen.getByRole('button', { name: 'Check for updates' })).toBeDisabled()
  })

  it('spins while a check runs, so it is plain that something is happening', async () => {
    renderIt({ latest: { ...DONE, ended: null, started_at: new Date().toISOString() } })
    const button = await screen.findByRole('button', { name: 'Check for updates' })
    await waitFor(() => expect(button).toHaveAttribute('aria-busy', 'true'))
    expect(button.querySelector('svg.motion-safe\\:animate-spin')).not.toBeNull()
  })

  it('a check the server never closed does not lock the button for good', async () => {
    renderIt({ latest: { ...DONE, ended: null, started_at: '2026-01-01T00:00:00Z' } })
    expect((await screen.findByRole('status')).textContent).toMatch(/did not finish/)
    const button = screen.getByRole('button', { name: 'Check for updates' })
    expect(button).toBeEnabled()
    expect(button).not.toHaveAttribute('aria-busy', 'true')
  })

  it('says what the last check did in plain words', async () => {
    renderIt({ latest: DONE })
    expect((await screen.findByRole('status')).textContent).toMatch(
      /4 emails: 3 updated jobs, 1 waits for you, 1 not about your applications/,
    )
  })

  it('says when a check did not finish', async () => {
    renderIt({ latest: { ...DONE, ended: 'failed' } })
    expect((await screen.findByRole('status')).textContent).toMatch(/did not finish/)
  })

  it('is not shown while Gmail is not connected', async () => {
    renderIt({ state: 'not_connected' })
    await waitFor(() => expect(screen.queryByRole('button')).toBeNull())
  })
})
