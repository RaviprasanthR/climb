import type { StageKey } from '@/theme/stages'
import type { RoundState } from './interviewApi'

/** The words and stage of a round in the Status column and on its card. Words always show. */
export function roundStatus(state: RoundState, round: number): { label: string; stage: StageKey } {
  if (state === 'failed') return { label: `Failed in round ${round}`, stage: 'failed' }
  if (state === 'cleared') return { label: `Round ${round} cleared`, stage: 'cleared' }
  return { label: `Round ${round} scheduled`, stage: 'scheduled' }
}

/** The status of an application that ended (007 Q1): its words always show. The colours are the
 * existing stage colours: red for rejected, green for an offer, the neutral blue for closed. */
export function outcomeStatus(outcome: 'rejected' | 'offer' | 'closed'): {
  label: string
  stage: StageKey
} {
  if (outcome === 'rejected') return { label: 'Rejected', stage: 'failed' }
  if (outcome === 'offer') return { label: 'Offer', stage: 'cleared' }
  return { label: 'Closed', stage: 'inquired' }
}
