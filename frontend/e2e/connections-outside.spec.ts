import { execSync } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// Quickstart of feature 008: a connection request recorded because of a LinkedIn post, with no job
// in the list. A synthetic acceptance email in the fake mailbox turns it Accepted, Home says what it
// was for, "Write the message" opens Mikasa with the recorded details (never the link), and the
// person marks the message sent. Runs only on the isolated climb-e2e stack, never on dev. Nothing is
// ever sent: Climb only records what the person did on LinkedIn.

const resume = fileURLToPath(
  new URL('../../backend/tests/fixtures/resumes/synthetic-mid-2page.pdf', import.meta.url),
)
const root = fileURLToPath(new URL('../..', import.meta.url))
const messages = `${root}/.e2e/fake_gmail/messages`
const acceptance = `${root}/backend/tests/fixtures/mail/acceptances/accept-01.eml`
const keyStatusFile = fileURLToPath(new URL('../../.e2e/fake_llm/key_status', import.meta.url))
const restartWorker = () =>
  execSync(
    process.env.E2E_RESTART_WORKER ??
      'docker compose -p climb-e2e -f docker-compose.yml -f docker-compose.e2e.yml restart worker',
    { cwd: root, stdio: 'inherit' },
  )

test('US1_US3_a_post_request_without_a_job_from_record_to_messaged', async ({ page, request }) => {
  test.setTimeout(300_000)

  writeFileSync(keyStatusFile, 'working\n')
  expect(
    (await request.post('/api/v1/data/delete-all', { data: { confirm: 'DELETE' } })).status(),
  ).toBe(204)
  restartWorker()
  rmSync(messages, { recursive: true, force: true })
  mkdirSync(messages, { recursive: true })
  const date = new Date(Date.now() - 60 * 60 * 1000).toUTCString().replace('GMT', '+0000')
  writeFileSync(
    `${messages}/acceptDana.eml`,
    readFileSync(acceptance, 'utf8').replace(/^Date: .*$/m, `Date: ${date}`),
    'utf8',
  )

  await page.goto('/')
  await page.getByLabel('Your name').fill('Jane')
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.locator('input[type="file"]').setInputFiles(resume)
  await expect(page.getByRole('heading', { name: 'Check your profile' })).toBeVisible({
    timeout: 90_000,
  })
  await page.getByRole('button', { name: 'Confirm profile' }).click()
  await page.getByLabel('Target roles').fill('Backend Engineer')
  await page.getByLabel('Target roles').press('Enter')
  await page.getByRole('button', { name: 'Finish setup' }).click()
  await expect(page.getByRole('heading', { name: 'Jobs', level: 1 })).toBeVisible()

  // US1: record a request because of a post; no job exists in the list.
  await page.goto('/actions')
  await page.getByRole('button', { name: 'Record for a post or new posting' }).click()
  await page.getByLabel('Post link').fill('https://www.linkedin.com/posts/dana-hiring-123')
  await page.getByLabel('Name').fill('Dana Fernandes')
  await page.getByLabel('Note (optional)').fill('backend team, mentioned Go')
  await page.getByRole('button', { name: 'Record', exact: true }).click()
  const table = page.getByRole('table', { name: 'Connection requests' })
  await expect(table).toContainText('Dana Fernandes')
  await expect(table).toContainText('Post by Dana Fernandes')
  await expect(table).toContainText('Pending')
  const jobs = await (await request.get('/api/v1/jobs?list=explore')).json()
  expect(jobs.items).toHaveLength(0) // FR-003: no job was made

  // Connect Gmail (the scripted Google) and check the mail.
  await page.goto('/settings/gmail')
  await page.getByLabel('Client ID').fill('demo-client.apps.example.invalid')
  await page.getByLabel('Client secret').fill('demo-client-secret-0123456789')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('button', { name: 'Connect Gmail' }).click()
  await expect(page.getByText('Connected as jane@example.invalid')).toBeVisible()
  await page.goto('/explore')
  await page.getByRole('button', { name: 'Check job-alert mail' }).click()
  await expect(page.getByText('Mail check finished.')).toBeVisible({ timeout: 120_000 })

  // US3: Home says what the request was for, and the message opens Mikasa with the details.
  await page.goto('/actions')
  const notices = page.getByRole('region', { name: 'Connection requests' })
  await expect(notices).toContainText('Dana Fernandes accepted your connection request')
  await expect(notices).toContainText('Post by Dana Fernandes')
  await notices.getByRole('button', { name: 'Write the message' }).click()
  const panel = page.getByRole('complementary', { name: 'Mikasa' })
  await expect(panel).toContainText('Write a short LinkedIn message to Dana Fernandes')
  await expect(panel).toContainText('Use the note I saved on that request.')
  await expect(panel).not.toContainText('backend team, mentioned Go') // read as data, not typed
  await expect(panel).not.toContainText('https://www.linkedin.com/posts/')

  // The person sent it on LinkedIn and says so; the request becomes Messaged.
  await page.goto('/actions')
  await page
    .getByRole('table', { name: 'Connection requests' })
    .getByRole('button', { name: 'I sent the message' })
    .click()
  await expect(page.getByRole('table', { name: 'Connection requests' })).toContainText('Messaged')
})
