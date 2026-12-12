import { expect, it, vi } from 'vitest'
import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'
import { createVersionedStorage } from '@/infrastructure/storage'

const previousSchema = z.object({ name: z.string() })
const schema = z.object({ title: z.string() })
const migrator = createJsonMigrator(1, schema, [
  defineMigration(1, previousSchema, schema, ({ name }) => ({ title: name })),
])

function storageWith(value: string | null) {
  const storage = {
    getItem: () => value,
    setItem: vi.fn((_key: string, updated: string) => {
      value = updated
    }),
  }
  return { storage, adapter: createVersionedStorage(() => storage, migrator) }
}

it('writes an upgraded document once and leaves current data unchanged on reload', () => {
  const { adapter, storage } = storageWith(JSON.stringify({ version: 0, state: { name: 'A' } }))
  expect(adapter.load('draft')).toEqual({ title: 'A' })
  expect(storage.setItem).toHaveBeenCalledWith(
    'draft',
    JSON.stringify({ version: 1, state: { title: 'A' } }),
  )
  expect(adapter.load('draft')).toEqual({ title: 'A' })
  expect(storage.setItem).toHaveBeenCalledTimes(1)
})

it.each(['{invalid', JSON.stringify({ version: 2, state: { title: 'A' } })])(
  'does not overwrite unreadable data: %s',
  (raw) => {
    const { adapter, storage } = storageWith(raw)
    const warning = vi.spyOn(console, 'warn').mockImplementation(() => {})
    try {
      expect(adapter.load('draft')).toBeNull()
      adapter.save('draft', { title: 'Replacement' })
      expect(storage.setItem).not.toHaveBeenCalled()
      expect(storage.getItem()).toBe(raw)
    } finally {
      warning.mockRestore()
    }
  },
)
