import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { problem, stubApi } from '@/test/api'
import { CorrectReading } from './CorrectReading'
import type { Reading } from './updateLine'

const reading = { id: 'r1', change: 'outcome_set', event: 'rejected' } as Reading

function renderIt(answer: unknown = { new_reading_id: null, change: null, undone: true }) {
  const calls = stubApi((call) => (call.method === 'POST' ? answer : undefined))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <CorrectReading reading={reading} />
    </QueryClientProvider>,
  )
  return calls
}

afterEach(() => vi.unstubAllGlobals())

describe('CorrectReading (007 US4)', () => {
  it('"Not a job email" sends the correction', async () => {
    const calls = renderIt()
    await userEvent.selectOptions(screen.getByLabelText('Correct this email'), 'Not a job email')
    expect(calls).toContainEqual({
      method: 'POST',
      path: '/mail/applications/r1/correct',
      body: { answer: 'not_job' },
    })
  })

  it('"It was an interview" sends the event', async () => {
    const calls = renderIt()
    await userEvent.selectOptions(screen.getByLabelText('Correct this email'), 'It was an interview')
    expect(calls.at(-1)?.body).toEqual({ answer: 'interview' })
  })

  it('says why when the job was changed since', async () => {
    renderIt(
      problem(409, 'Conflict', {
        detail: 'The job was changed after this was read, so Undo would lose that change.',
        reason: 'changed_since',
      }),
    )
    await userEvent.selectOptions(screen.getByLabelText('Correct this email'), 'Not a job email')
    expect((await screen.findByRole('alert')).textContent).toMatch(/changed after this was read/)
  })
})
