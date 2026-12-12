import { expect, it, vi } from 'vitest'
import { composerMigrator, decodeComposer } from '@/infrastructure/instructions/migrations'

const textPrompts = [
  'Plain text',
  '{"task":"implement"}',
  '{"draft":"write a plan"}',
  '{"submissionId":"literal text"}',
  '{"text":"sample","submissionId":"example","other":true}',
]

it.each(textPrompts)('preserves plain-text prompts: %s', (raw) => {
  const id = vi.fn(() => 'generated')
  const migrator = composerMigrator(id)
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
    const legacy = [
      { ...draft, modelProfile: 'high' },
      { modelProfile: 'high', draft },
    ]
    for (const state of legacy) {
      const document = decodeComposer(JSON.stringify(state))
      const result = migrator.migrate(document)
      expect(result.state).toEqual({ modelProfile: 'high', draft })
      expect(result.migrated).toBe(true)
    }
  }
  expect(id).not.toHaveBeenCalled()
})

it('retains a saved selection without creating an empty draft', () => {
  const migrator = composerMigrator(() => 'unused')
  const raw = JSON.stringify({ modelProfile: 'low', text: '', submissionId: 'old' })
  const result = migrator.migrate(decodeComposer(raw))
  expect(result.state).toEqual({ modelProfile: 'low', draft: null })
})

it('does not interpret invalid versioned data as a legacy prompt', () => {
  const migrator = composerMigrator(() => 'unused')
  const document = decodeComposer('{"version":2,"state":{}}')
  expect(() => migrator.migrate(document)).toThrow('Unsupported JSON version')
})
