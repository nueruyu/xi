import { expect, it, vi } from 'vitest'
import { z } from 'zod'
import {
  addProperty,
  createJsonMigrator,
  defineMigration,
  renameProperty,
} from '../../src/index.js'

const v0 = z.object({ name: z.string() })
const v1 = z.object({ title: z.string() })
const v2 = v1.extend({ count: z.number() })
const migrator = createJsonMigrator(v2, [
  defineMigration(v0, v1, [renameProperty('name', 'title')]),
  defineMigration(v1, v2, [addProperty('count', 0)]),
])

it('upgrades every intervening version and validates the final state', () => {
  const state = { title: 'Example', count: 0 }
  expect(migrator.migrate({ version: 0, state: { name: 'Example' } })).toEqual({
    state,
    migrated: true,
  })
  expect(migrator.migrate({ version: 1, state: { title: 'Example' } })).toEqual({
    state,
    migrated: true,
  })
  expect(migrator.migrate(migrator.document(state))).toEqual({ state, migrated: false })
  expect(migrator.document(state)).toEqual({ version: 2, state })
})

it('rejects unsupported versions and malformed documents', () => {
  expect(() => migrator.migrate({ version: 3, state: {} })).toThrow('Unsupported JSON version')
  for (const version of [-1, 0.5, '1']) {
    expect(() => migrator.migrate({ version, state: {} })).toThrow()
  }
  expect(() => migrator.migrate({ version: 0, state: { title: 'Wrong version' } })).toThrow()
  expect(() => migrator.migrate({ version: 2, state: { title: 'Missing count' } })).toThrow()
})

it('rejects an invalid intermediate result before invoking the next revision', () => {
  const next = vi.fn((state: z.infer<typeof v1>) => ({ ...state, count: 0 }))
  const broken = createJsonMigrator(v2, [
    defineMigration(v0, v1, [addProperty('title', 42)]),
    defineMigration(v1, v2, next),
  ])
  expect(() => broken.migrate({ version: 0, state: { name: 'Example' } })).toThrow()
  expect(next).not.toHaveBeenCalled()
})
