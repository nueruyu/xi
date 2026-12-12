import { expect, it, vi } from 'vitest'
import { composerMigrator, decodeComposer } from '@/infrastructure/instructions/migrations'

it('restores original prompt text including JSON-looking text', () => {
  const id = vi.fn(() => 'generated')
  const migrator = composerMigrator(id)
  const raw = '{"task":"implement"}'
  expect(migrator.migrate(decodeComposer(raw))).toEqual({
    state: { modelProfile: 'medium', draft: { text: raw, submissionId: 'generated' } },
    migrated: true,
  })
  expect(id).toHaveBeenCalledOnce()
})

it('preserves delivery identity and target', () => {
  const id = vi.fn(() => 'unused')
  const migrator = composerMigrator(id)
  for (const attemptedRun of [undefined, null, 'running']) {
    const draft = { text: 'Retry', submissionId: 'existing', attemptedRun }
    const legacy = [{ ...draft, modelProfile: 'high' }, { modelProfile: 'high', draft }]
    for (const state of legacy) {
      expect(migrator.migrate(decodeComposer(JSON.stringify(state)))).toEqual({
        state: { modelProfile: 'high', draft },
        migrated: true,
      })
    }
  }
  expect(id).not.toHaveBeenCalled()
})

it('retains a saved selection without creating an empty draft', () => {
  const migrator = composerMigrator(() => 'unused')
  const legacy = { modelProfile: 'low', text: '', submissionId: 'old' }
  expect(migrator.migrate(decodeComposer(JSON.stringify(legacy))).state).toEqual({
    modelProfile: 'low',
    draft: null,
  })
})
