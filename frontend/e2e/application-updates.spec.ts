import { execSync } from 'node:child_process'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { expect, test, type APIRequestContext } from '@playwright/test'

// Feature 007 quickstart: "Check for updates" reads application emails only. A rejection is
// applied and undone, an email that waits is linked to a job, a reading is corrected as "Not a
// job email", and the Explore button reads job alerts only. The mailbox holds synthetic emails
// from backend/tests/fixtures/mail/applications, re-dated to an hour ago. Nothing is ever sent.

const root = fileURLToPath(new URL('../..', import.meta.url))
const fixtures = `${root}/backend/tests/fixtures/mail/applications`
const messages = `${root}/.e2e/fake_gmail/messages`
const resume = `${root}/backend/tests/fixtures/resumes/synthetic-mid-2page.pdf`
const keyStatusFile = `${root}/.e2e/fake_llm/key_status`
const restartWorker = () =>
  execSync(
    process.env.E2E_RESTART_WORKER ??
      'docker compose -p climb-e2e -f docker-compose.yml -f docker-compose.e2e.yml restart worker',
    { cwd: root, stdio: 'inherit' },
  )

/** Put a fixture email into the fake mailbox, dated an hour ago, under its own Message-ID. */
function stage(name: string) {
  mkdirSync(messages, { recursive: true })
  const date = new Date(Date.now() - 60 * 60 * 1000).toUTCString().replace('GMT', '+0000')
  const text = readFileSync(`${fixtures}/${name}.eml`, 'utf8')
    .replace(/^Date: .*$/m, `Date: ${date}`)
    .replace(/^Message-ID: .*$/m, `Message-ID: <${name}@mail.example.invalid>`)
  writeFileSync(`${messages}/${name}.eml`, text, 'utf8')
}

type Reading = { id: string; company: string | null; change: string; event: string | null }
const readings = async (request: APIRequestContext): Promise<Reading[]> =>
  (await (await request.get('/api/v1/mail/applications')).json()).items
type Job = { id: string; company_name: string; title: string; outcome?: string | null }
const pipeline = async (request: APIRequestContext): Promise<Job[]> =>
  (await (await request.get('/api/v1/jobs?list=pipeline')).json()).items

test('US6_check_for_updates_journey', async ({ page, request }) => {
  test.setTimeout(300_000)

  // A clean start, and a mailbox with a rejection, an interview invitation for a job Climb does
  // not have, and an email that only uses the same words.
  writeFileSync(keyStatusFile, 'working\n')
  expect(
    (await request.post('/api/v1/data/delete-all', { data: { confirm: 'DELETE' } })).status(),
  ).toBe(204)
  restartWorker()
  rmSync(messages, { recursive: true, force: true })
  for (const name of ['app-rejected-01', 'app-interview-01', 'lookalike']) stage(name)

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

  // A job the waiting email can be linked to: applied, at a company the emails are not about.
  const pasted = await request.post('/api/v1/jobs/paste', {
    data: {
      url: 'https://jobs.example.com/alpha/backend-1',
      title: 'Backend Engineer',
      company: 'Example Alpha',
      link_only: true,
    },
  })
  expect(pasted.status()).toBe(201)
  const mine = await pasted.json()
  expect((await request.post(`/api/v1/jobs/${mine.id}/applied`)).status()).toBeLessThan(300)

  // Connect Gmail (the scripted Google agrees at once).
  await page.goto('/settings/gmail')
  await page.getByLabel('Client ID').fill('demo-client.apps.example.invalid')
  await page.getByLabel('Client secret').fill('demo-client-secret-0123456789')
  await page.getByRole('button', { name: 'Save', exact: true }).click()
  await page.getByRole('button', { name: 'Connect Gmail' }).click()
  await expect(page.getByText('Connected as jane@example.invalid')).toBeVisible()
  await expect(page.getByRole('button', { name: /^Check/ })).toHaveCount(0) // no button in Settings

  // 1. Jobs: Check for updates. The line says what it did.
  await page.goto('/')
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await expect(page.getByRole('status').filter({ hasText: /emails?:/ })).toContainText(
    /1 updated job, 1 waits for you, 1 not about your applications/,
    { timeout: 120_000 },
  )

  // 2. The rejection was applied: a job at Cyberdyne with the outcome rejected.
  await expect
    .poll(async () => (await pipeline(request)).find((j) => j.company_name === 'Cyberdyne Analytics')?.outcome)
    .toBe('rejected')
  await page.goto('/actions') // notices live in the Actions tab
  await page.getByRole('button', { name: '1 update from email' }).click()
  const notice = page.getByRole('region', { name: 'Updates from email' })
  await expect(notice).toContainText('Cyberdyne Analytics')

  // 3. Undo puts it back: the job it made is gone.
  await notice.getByRole('button', { name: 'Undo' }).click()
  await expect
    .poll(async () => (await pipeline(request)).some((j) => j.company_name === 'Cyberdyne Analytics'))
    .toBe(false)

  // 4. The interview invitation waits (no such job); the person links it to their job.
  const waiting = page.getByRole('region', { name: 'Emails waiting for you' })
  await expect(waiting).toContainText('Tyrell Software')
  await waiting.getByRole('combobox').selectOption({ label: 'Example Alpha, Backend Engineer' })
  await waiting.getByRole('button', { name: 'This is the job' }).click()
  await expect(waiting).toHaveCount(0)

  // 5. "Not a job email" on the job's own history: the reading is corrected and remembered.
  await page.goto(`/jobs/${mine.id}`)
  const history = page.getByRole('region', { name: 'Updates from email' })
  await expect(history).toContainText('Tyrell Software')
  await history.getByLabel('Correct this email').selectOption({ label: 'Not a job email' })
  await expect
    .poll(async () => ((await (await request.get('/api/v1/mail/corrections')).json()) as unknown[]).length)
    .toBe(1)

  // 6. Explore reads job alerts only: a second rejection in the mailbox is left for Check for updates.
  stage('app-rejected-02')
  await page.goto('/explore')
  await page.getByRole('button', { name: 'Check job-alert mail' }).click()
  await expect(page.getByText('Mail check finished.')).toBeVisible({ timeout: 120_000 })
  expect((await readings(request)).some((r) => r.company === 'Aperture Cloudworks')).toBe(false)
  await page.goto('/')
  await page.getByRole('button', { name: 'Check for updates' }).click()
  await expect
    .poll(async () => (await readings(request)).some((r) => r.company === 'Aperture Cloudworks'), {
      timeout: 120_000,
    })
    .toBe(true)
})
