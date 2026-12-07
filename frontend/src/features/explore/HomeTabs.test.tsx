import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { stubApi } from '@/test/api'
import { HomeTabs } from './HomeTabs'

const job = (id: string, seen: string, state = 'applied') => ({
  id,
  first_seen_at: seen,
  state,
  outcome: null,
  interview: null,
})

function renderAt(path: string, world: { explore: string; notices: unknown[] }) {
  stubApi((call) => {
    if (call.path.startsWith('/jobs?list=explore')) return { items: [job('e1', world.explore)] }
    if (call.path.startsWith('/jobs?list=pipeline')) return { items: [job('p1', '2026-12-01')] }
    if (call.path === '/connections/notices') return world.notices
    if (call.path === '/mail/applications/notice') return { changed: 0, waiting: 0 }
    return undefined
  })
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <HomeTabs />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const tab = (name: string) =>
  within(screen.getByRole('navigation', { name: 'Jobs tabs' })).getByRole('link', {
    name: new RegExp(`^${name}`),
  })

beforeEach(() => localStorage.clear())
afterEach(() => vi.unstubAllGlobals())

describe('HomeTabs red dots', () => {
  it('shows a dot on Explore once a newer job is found, and on Actions while something waits', async () => {
    localStorage.setItem('climb.seen.explore', '2026-12-01T00:00:00Z')
    localStorage.setItem('climb.seen.pipeline', 'p1:applied::0')
    renderAt('/', {
      explore: '2026-12-05T00:00:00Z',
      notices: [{ kind: 'waiting', connection: { id: 'c1' }, acceptance: null }],
    })
    await vi.waitFor(() => expect(tab('Explore')).toHaveTextContent('Explore (new)'))
    await vi.waitFor(() => expect(tab('Actions')).toHaveTextContent('Actions (new)'))
    expect(tab('In pipeline').textContent).toBe('In pipeline')
  })

  it('opening a tab clears its dot, and a first visit shows no dot for old jobs', async () => {
    localStorage.setItem('climb.seen.explore', '2026-12-01T00:00:00Z')
    const { unmount } = renderAt('/explore', { explore: '2026-12-05T00:00:00Z', notices: [] })
    await vi.waitFor(() =>
      expect(localStorage.getItem('climb.seen.explore')).toBe('2026-12-05T00:00:00Z'),
    )
    expect(localStorage.getItem('climb.seen.pipeline')).toBe('p1:applied::0') // first visit
    unmount()
    renderAt('/', { explore: '2026-12-05T00:00:00Z', notices: [] })
    await screen.findByRole('navigation', { name: 'Jobs tabs' })
    await new Promise((r) => setTimeout(r, 50))
    expect(tab('Explore').textContent).toBe('Explore')
    expect(tab('Actions').textContent).toBe('Actions')
  })
})
