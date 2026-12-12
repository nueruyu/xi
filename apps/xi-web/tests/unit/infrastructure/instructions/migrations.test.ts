import { expect, it, vi } from 'vitest'
import { composerMigrator, decodeComposer } from '@/infrastructure/instructions/migrations'

it('restores original prompt text including JSON-looking text', () => {
  const id = vi.fn(() => 'generated')
  const migrator = composerMigrator(id)
  const raw = '{"task":"implement"}'
  const result = migrator.migrate(decodeComposer(raw))
  expect(result.state).toEqual({
    modelProfile: 'medium',
    draft: { text: raw, submissionId: 'generated' },
  })
  expect(result.migrated).toBe(true)
  expect(id).toHaveBeenCalledOnce()
})

it('preserves delivery identity and target', () => {
  const id = vi.fn(() => 'unused')
  const migrator = composerMigrator(id)
  for (const attemptedRun of [undefined, null, 'running']) {
    const draft = { text: 'Retry', submissionId: 'existing', attemptedRun }
    const legacy = [{ ...draft, modelProfile: 'high' }, { modelProfile: 'high', draft }]
    for (const state of legacy) {
      const result = migrator.migrate(decodeComposer(JSON.stringify(state)))
      expect(result.state).toEqual({ modelProfile: 'high', draft })
      expect(result.migrated).toBe(true)
    }
  }
  expect(id).not.toHaveBeenCalled()
})

it('retains a saved selection without creating an empty draft', () => {
  const migrator = composerMigrator(() => 'unused')
  const legacy = { modelProfile: 'low', text: '', submissionId: 'old' }
  const result = migrator.migrate(decodeComposer(JSON.stringify(legacy)))
  expect(result.state).toEqual({ modelProfile: 'low', draft: null })
})
