import { expect, it, vi } from 'vitest'
import { z } from 'zod'
import { atProperty, defineMigration, renameProperty, transform } from '../../src/index.js'

const source = z.object({ name: z.string() })
const target = z.object({ title: z.string() })

it('validates the source before running a custom transformation', () => {
  const convert = vi.fn(({ name }: z.infer<typeof source>) => ({ title: name }))
  const migration = defineMigration(1, source, target, convert)
  expect(() => migration.migrate({ name: 42 })).toThrow()
  expect(convert).not.toHaveBeenCalled()
  expect(migration.migrate({ name: 'Example' })).toEqual({ title: 'Example' })
})

it('validates a transformed revision and allows custom steps in a sequence', () => {
  const migration = defineMigration(1, source, target, [
    renameProperty('name', 'title'),
    transform(target, ({ title }) => ({ title: title.toUpperCase() })),
  ])
  expect(migration.migrate({ name: 'Example' })).toEqual({ title: 'EXAMPLE' })
  const broken = defineMigration(1, source, target, () => ({ title: 42 }))
  expect(() => broken.migrate({ name: 'A' })).toThrow()
})

it('rejects data stripped by validation before applying operations', () => {
  const migration = defineMigration(1, source, target, [renameProperty('name', 'title')])
  const input = { name: 'A', title: 'Keep' }
  expect(() => migration.migrate(input)).toThrow('$.title')

  const nested = defineMigration(
    1,
    z.object({ item: source }),
    z.object({ item: target }),
    [atProperty('item', renameProperty('name', 'title'))],
  )
  expect(() => nested.migrate({ item: input })).toThrow('$.item.title')
  expect(input).toEqual({ name: 'A', title: 'Keep' })
})

it('requires explicit removal and permits validation to fill absent defaults', () => {
  const migration = defineMigration(1, source, target, ({ name }) => ({
    title: name,
    unexpected: 42,
  }))
  expect(() => migration.migrate({ name: 'A' })).toThrow('$.unexpected')
  const defaults = z.object({ name: z.string().default('Default') })
  const restore = defineMigration(1, defaults, target, ({ name }) => ({ title: name }))
  expect(restore.migrate({})).toEqual({ title: 'Default' })
})

it('rejects silent coercion and data removal by a custom operation schema', () => {
  const numeric = z.object({ count: z.coerce.number() })
  const input = { count: '1' }
  const convert = transform(numeric, (state) => state)
  expect(() => convert(input)).toThrow('$.count')
  expect(() => transform(source, (state) => state)({ name: 'A', extra: 1 })).toThrow('$.extra')
})
