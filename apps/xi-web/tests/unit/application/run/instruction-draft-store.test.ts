import { expect, it } from 'vitest'
import { createInstructionDraftStore, type InstructionDraft } from '@/application/run'

it('keeps one draft per session and never clears a newer draft when delivery settles', () => {
  const saved = new Map<string, InstructionDraft | null>()
  let sequence = 0
  const draftStore = createInstructionDraftStore(
    {
      load: (id) => saved.get(id) ?? null,
      save: (id, draft) => {
        saved.set(id, draft)
      },
    },
    () => String(++sequence),
  )
  draftStore.setText('one', 'original')
  const store = draftStore.getSessionStore('one')
  const original = store.getState()!
  draftStore.recordDeliveryAttempt('one', original.submissionId, null)
  draftStore.append('one', 'ignored')
  expect(store.getState()).toEqual({ ...original, attemptedRun: null })
  draftStore.setText('one', 'new draft')
  const next = store.getState()
  draftStore.recordDeliveryOutcome('one', original.submissionId, 'delivered')
  expect(draftStore.getSessionStore('one')).toBe(store)
  expect(store.getState()).toBe(next)
  expect(saved.get('one')).toBe(next)
  expect(draftStore.getSessionStore('two').getState()).toBeNull()
})
