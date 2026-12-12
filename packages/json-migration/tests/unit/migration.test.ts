import { expect, it, vi } from 'vitest'
import { z } from 'zod'
import { defineMigration, renameProperty, transform } from '../../src/index.js'

it('validates the source before running a custom transformation', () => {
  const source = z.object({ name: z.string() })
  const target = z.object({ title: z.string() })
  const convert = vi.fn(({ name }: z.infer<typeof source>) => ({ title: name }))
  const migration = defineMigration(source, target, convert)
  expect(() => migration({ name: 42 })).toThrow()
  expect(convert).not.toHaveBeenCalled()
  expect(migration({ name: 'Example' })).toEqual({ title: 'Example' })
})

it('validates a transformed revision and allows custom steps in a sequence', () => {
  const source = z.object({ name: z.string() })
  const target = z.object({ title: z.string() })
  const migration = defineMigration(source, target, [
    renameProperty('name', 'title'),
    transform(target, ({ title }) => ({ title: title.toUpperCase() })),
  ])
  expect(migration({ name: 'Example' })).toEqual({ title: 'EXAMPLE' })
  expect(() => defineMigration(source, target, () => ({ title: 42 }))({ name: 'A' })).toThrow()
})
