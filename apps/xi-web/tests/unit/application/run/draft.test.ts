import { expect, it } from 'vitest'
import { createInstructionDrafts, type InstructionDraft } from '@/application/run'

it('keeps one draft per session and never clears a newer draft when delivery settles', () => {
  const saved = new Map<string, InstructionDraft | null>()
  let sequence = 0
  const drafts = createInstructionDrafts(
    {
      load: (id) => saved.get(id) ?? null,
      save: (id, draft) => {
        saved.set(id, draft)
      },
    },
    () => String(++sequence),
  )
  drafts.setText('one', 'original')
  const store = drafts.store('one')
  const original = store.getState()!
  drafts.rememberDelivery('one', original.submissionId, null)
  drafts.append('one', 'ignored')
  expect(store.getState()).toEqual({ ...original, attemptedRun: null })
  drafts.setText('one', 'new draft')
  const next = store.getState()
  drafts.settle('one', original.submissionId, 'delivered')
  expect(drafts.store('one')).toBe(store)
  expect(store.getState()).toBe(next)
  expect(saved.get('one')).toBe(next)
  expect(drafts.store('two').getState()).toBeNull()
})
