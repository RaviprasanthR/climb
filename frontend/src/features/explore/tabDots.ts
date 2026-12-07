import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useLocation } from 'react-router'
import { apiFetch } from '@/api/client'
import type { components } from '@/api/schema'
import type { JobPage } from './api'

type Notice = components['schemas']['NoticeOut']
export type TabKey = 'pipeline' | 'explore' | 'actions'
const PATHS: Record<TabKey, string> = { pipeline: '/', explore: '/explore', actions: '/actions' }

// shortcut: "seen" is kept per browser in localStorage, not on the server; move it server-side if
// the app ever has more than one browser per person.
const storageKey = (tab: TabKey) => `climb.seen.${tab}`
const read = (tab: TabKey) => localStorage.getItem(storageKey(tab))

/** What each tab shows that can change: the newest jobs found, the pipeline's jobs and their
 * state, and the things waiting for the person. A change since the tab was last open is a dot. */
function useSignatures(): Record<TabKey, string | undefined> {
  const explore = useQuery({
    queryKey: ['jobs', 'explore', 'dot'],
    queryFn: () => apiFetch<JobPage>('/jobs?list=explore&sort=newest'),
    select: (page) =>
      page.items
        .map((j) => j.first_seen_at)
        .sort()
        .at(-1) ?? '',
  })
  const pipeline = useQuery({
    queryKey: ['jobs', 'pipeline', 'dot'],
    queryFn: () => apiFetch<JobPage>('/jobs?list=pipeline'),
    select: (page) =>
      page.items.map((j) => `${j.id}:${j.state}:${j.outcome ?? ''}:${j.interview ? 1 : 0}`).join(),
  })
  const notices = useQuery({
    queryKey: ['connections', 'notices'],
    queryFn: () => apiFetch<Notice[]>('/connections/notices'),
    refetchOnWindowFocus: false,
  })
  const applications = useQuery({
    queryKey: ['applications-notice'],
    queryFn: () => apiFetch<{ changed?: number; waiting?: number }>('/mail/applications/notice'),
  })
  const actions =
    notices.data && applications.data
      ? [
          ...notices.data.map((n) => `${n.kind}:${n.connection?.id ?? n.acceptance?.id ?? ''}`),
          `apps:${applications.data.changed ?? 0}:${applications.data.waiting ?? 0}`,
        ].join()
      : undefined
  return { explore: explore.data, pipeline: pipeline.data, actions }
}

function changed(tab: TabKey, now: string | undefined, seen: string | null): boolean {
  if (now === undefined) return false
  if (tab === 'actions') return seen === null ? now !== 'apps:0:0' : now !== seen
  if (seen === null) return false // first visit: nothing to compare with yet
  return tab === 'explore' ? now > seen : now !== seen
}

/** Red dots for the Jobs tabs; opening a tab marks what it shows as seen. */
export function useTabDots(): Record<TabKey, boolean> {
  const { pathname } = useLocation()
  const now = useSignatures()
  useEffect(() => {
    for (const tab of Object.keys(PATHS) as TabKey[]) {
      const value = now[tab]
      if (value === undefined) continue
      const first = read(tab) === null && tab !== 'actions'
      if ((pathname === PATHS[tab] || first) && read(tab) !== value) {
        localStorage.setItem(storageKey(tab), value) // read on the next render, no state needed
      }
    }
  }, [pathname, now.explore, now.pipeline, now.actions]) // eslint-disable-line react-hooks/exhaustive-deps
  return {
    pipeline: pathname !== PATHS.pipeline && changed('pipeline', now.pipeline, read('pipeline')),
    explore: pathname !== PATHS.explore && changed('explore', now.explore, read('explore')),
    actions: pathname !== PATHS.actions && changed('actions', now.actions, read('actions')),
  }
}
