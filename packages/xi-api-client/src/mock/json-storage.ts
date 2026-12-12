import type { JsonMigrator } from 'json-migration'
import type { MockStorage } from './models.js'

export function saveMockStorage<T>(
  storage: MockStorage,
  key: string,
  migrator: JsonMigrator<T>,
  state: T,
) {
  storage.setItem(key, JSON.stringify(migrator.document(state)))
}

export function loadMockStorage<T>(
  storage: MockStorage,
  key: string,
  migrator: JsonMigrator<T>,
): T | null {
  const raw = storage.getItem(key)
  if (raw === null) return null
  const parsed: unknown = JSON.parse(raw)
  const document = Array.isArray(parsed) ? { version: 0, state: parsed } : parsed
  const result = migrator.migrate(document)
  if (result.migrated) saveMockStorage(storage, key, migrator, result.state)
  return result.state
}
