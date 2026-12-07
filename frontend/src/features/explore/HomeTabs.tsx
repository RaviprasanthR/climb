import { PageTabs } from '@/components/PageTabs'
import { useTabDots } from './tabDots'

/** The tabs of Jobs: the jobs already applied to or asked about (the default), new jobs to look
 * at, and the things waiting for the person. A red dot marks a tab with something new. */
export function HomeTabs() {
  const dots = useTabDots()
  return (
    <PageTabs
      label="Jobs tabs"
      tabs={[
        { to: '/', label: 'In pipeline', dot: dots.pipeline },
        { to: '/explore', label: 'Explore', dot: dots.explore },
        { to: '/actions', label: 'Actions', dot: dots.actions },
      ]}
    />
  )
}
