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
const first = defineMigration(1, v0, v1, [renameProperty('name', 'title')])
const second = defineMigration(2, v1, v2, [addProperty('count', 0)])
const migrator = createJsonMigrator(2, v2, [second, first])

it('upgrades by explicit version regardless of registration order', () => {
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

it('rejects missing, duplicate and invalid revision numbers during registration', () => {
  expect(() => createJsonMigrator(2, v2, [second])).toThrow('Missing JSON migration version: 1')
  expect(() => createJsonMigrator(2, v2, [first])).toThrow('Missing JSON migration version: 2')
  expect(() => createJsonMigrator(2, v2, [first, first])).toThrow('Duplicate JSON migration')
  expect(() => createJsonMigrator(1, v1, [second])).toThrow('Invalid JSON migration version')
  expect(() => createJsonMigrator(-1, v0, [])).toThrow('Invalid latest JSON version')
  for (const version of [0, -1, 1.5, NaN]) {
    const invalid = { ...first, version }
    expect(() => createJsonMigrator(1, v1, [invalid])).toThrow('Invalid JSON migration version')
  }
  expect(createJsonMigrator(0, v0, []).version).toBe(0)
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
  const broken = createJsonMigrator(2, v2, [
    defineMigration(1, v0, v1, [addProperty('title', 42)]),
    defineMigration(2, v1, v2, next),
  ])
  expect(() => broken.migrate({ version: 0, state: { name: 'Example' } })).toThrow()
  expect(next).not.toHaveBeenCalled()
})

it('rejects unknown data in current documents and at the write boundary', () => {
  const state = { title: 'Example', count: 0, extra: 'Keep' }
  expect(() => migrator.migrate({ version: 2, state })).toThrow('$.extra')
  expect(() => migrator.document(state)).toThrow('$.extra')
})
