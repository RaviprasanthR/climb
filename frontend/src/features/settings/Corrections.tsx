import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiFetch } from '@/api/client'
import type { components } from '@/api/schema'
import { Button } from '@/components/ui/button'
import { ANSWER_WORDS } from '@/features/home/updateLine'

type Correction = components['schemas']['CorrectionOut']

const KEY = ['corrections'] as const

/** Settings > Gmail: the corrections the person made, each with Remove (007 FR-019). Nothing is
 * shown until one is made. */
export function Corrections() {
  const client = useQueryClient()
  const list = useQuery({ queryKey: KEY, queryFn: () => apiFetch<Correction[]>('/mail/corrections') })
  const remove = useMutation({
    mutationFn: (id: string) => apiFetch(`/mail/corrections/${id}`, { method: 'DELETE' }),
    onSuccess: () => client.invalidateQueries({ queryKey: KEY }),
  })
  const items = list.data ?? []
  if (items.length === 0) return null
  return (
    <section aria-label="Remembered corrections" className="space-y-2 text-sm">
      <h3 className="font-semibold">Remembered corrections</h3>
      <p className="text-muted-small">
        When an email from the same sender has the same subject shape, Climb uses your answer.
      </p>
      <ul className="space-y-2">
        {items.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            <span>
              {c.sender}, “{c.subject_shape}”: {(ANSWER_WORDS[c.answer] ?? c.answer).toLowerCase()}
            </span>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={remove.isPending}
              onClick={() => remove.mutate(c.id)}
            >
              Remove
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}
