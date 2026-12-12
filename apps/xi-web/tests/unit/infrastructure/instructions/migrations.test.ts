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

it.each([undefined, null, 'running'])(
  'preserves the delivery identity and target %s',
  (attemptedRun) => {
    const id = vi.fn(() => 'unused')
    const migrator = composerMigrator(id)
    const draft = { text: 'Retry', submissionId: 'existing', attemptedRun }
    for (const legacy of [{ ...draft, modelProfile: 'high' }, { modelProfile: 'high', draft }]) {
      expect(migrator.migrate(decodeComposer(JSON.stringify(legacy)))).toEqual({
        state: { modelProfile: 'high', draft },
        migrated: true,
      })
    }
    expect(id).not.toHaveBeenCalled()
  },
)

it('retains a saved selection without creating an empty draft', () => {
  const migrator = composerMigrator(() => 'unused')
  const legacy = { modelProfile: 'low', text: '', submissionId: 'old' }
  expect(migrator.migrate(decodeComposer(JSON.stringify(legacy))).state).toEqual({
    modelProfile: 'low',
    draft: null,
  })
})
