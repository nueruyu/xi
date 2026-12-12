import { expect, it } from 'vitest'
import { createInstructionComposerStore, type InstructionComposerState } from '@/application/run'

function makeStore() {
  const saved = new Map<string, InstructionComposerState>()
  let sequence = 0
  const composer = createInstructionComposerStore(
    {
      load: (id) => saved.get(id) ?? null,
      save: (id, state) => {
        saved.set(id, state)
      },
    },
    () => String(++sequence),
  )
  return { composer, saved, submissionCount: () => sequence }
}

it('persists the selected profile without creating a draft or submission ID', () => {
  const { composer, saved, submissionCount } = makeStore()
  composer.setModelProfile('one', 'high')
  expect(saved.get('one')).toEqual({ modelProfile: 'high', draft: null })
  expect(composer.getSessionStore('two').getState()).toEqual({
    modelProfile: 'medium',
    draft: null,
  })
  expect(submissionCount()).toBe(0)
  composer.setText('one', 'original')
  composer.setText('one', '')
  expect(saved.get('one')).toEqual({ modelProfile: 'high', draft: null })
  expect(submissionCount()).toBe(1)
})

it('keeps the original request on retry and retains the selection after delivery', () => {
  const { composer } = makeStore()
  composer.setModelProfile('one', 'high')
  composer.setText('one', 'original')
  const store = composer.getSessionStore('one')
  const original = store.getState().draft!
  const attempt = composer.recordDeliveryAttempt('one', original.submissionId, null)
  composer.setModelProfile('one', 'low')
  composer.append('one', 'ignored')
  expect(composer.recordDeliveryAttempt('one', original.submissionId, 'other')).toMatchObject({
    runId: null,
    modelProfile: 'high',
    draft: original,
  })
  expect(attempt).toMatchObject({ runId: null, modelProfile: 'high', draft: original })
  composer.recordDeliveryOutcome('one', original.submissionId, 'delivered')
  expect(store.getState()).toEqual({ modelProfile: 'high', draft: null })
})

it('never clears a newer draft when an earlier delivery settles', () => {
  const { composer, saved } = makeStore()
  composer.setText('one', 'original')
  const store = composer.getSessionStore('one')
  const original = store.getState().draft!
  composer.recordDeliveryAttempt('one', original.submissionId, null)
  composer.setText('one', 'new draft')
  const next = store.getState()
  composer.recordDeliveryOutcome('one', original.submissionId, 'delivered')
  expect(composer.getSessionStore('one')).toBe(store)
  expect(store.getState()).toBe(next)
  expect(saved.get('one')).toBe(next)
  expect(composer.recordDeliveryAttempt('one', original.submissionId, null)).toBeNull()
})
