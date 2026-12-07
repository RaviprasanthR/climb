import type { components } from '@/api/schema'

type Connection = components['schemas']['ConnectionOut']

/** What a request was for, in one place so the list, the notices and the message to Mikasa agree
 * (008 FR-012): a listed job, a LinkedIn post, or a job posting outside the list. */
export function forLabel(c: Connection): string {
  if (c.job) return `${c.job.title} at ${c.job.company}`
  if (c.source?.title && c.source.company) return `${c.source.title} at ${c.source.company}`
  return `Post by ${c.contact_name}`
}

/** The post or posting link, when there is one. It is only ever shown as a link; Climb never
 * opens or fetches it (008 FR-004). */
export function forLink(c: Connection): string | undefined {
  return c.source?.link
}

export const KIND_LABEL = {
  job: 'Listed job',
  post: 'LinkedIn post',
  posting: 'Job posting',
} as const
