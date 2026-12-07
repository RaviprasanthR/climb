import { ApplicationsNotice } from '@/features/home/ApplicationsNotice'
import { ConnectionNotices } from '@/features/home/ConnectionNotices'
import { ReviewNotice } from '@/features/home/ReviewNotice'
import { WaitingUpdates } from '@/features/home/WaitingUpdates'
import { ConnectionsTab } from './ConnectionsTab'
import { HomeTabs } from './HomeTabs'

/** Everything waiting for the person in one tab: the notices that used to sit above the job lists,
 * then every connection request recorded. */
export function ActionsPage() {
  return (
    <section className="ht-fit-page space-y-4">
      <h1 className="text-2xl font-semibold">Jobs</h1>
      <HomeTabs />
      <ReviewNotice />
      <ApplicationsNotice />
      <WaitingUpdates />
      <ConnectionNotices />
      <h2 className="text-lg font-semibold">Connection requests</h2>
      <ConnectionsTab />
    </section>
  )
}
