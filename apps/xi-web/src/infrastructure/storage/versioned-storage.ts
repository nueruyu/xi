import type { JsonMigrator } from 'json-migration'

type StorageAccess = Pick<Storage, 'getItem' | 'setItem'>

export function createVersionedStorage<T>(
  storage: () => StorageAccess,
  migrator: JsonMigrator<T>,
  decode: (raw: string) => unknown = JSON.parse,
) {
  const blocked = new Set<string>()

  function save(key: string, state: T) {
    if (blocked.has(key)) return
    try {
      storage().setItem(key, JSON.stringify(migrator.document(state)))
    } catch {
      // In-memory editing remains available when storage is unavailable.
    }
  }

  function load(key: string): T | null {
    try {
      const raw = storage().getItem(key)
      if (raw === null) return null
      const result = migrator.migrate(decode(raw))
      if (result.migrated) save(key, result.state)
      return result.state
    } catch {
      // Preserve unreadable or newer data instead of replacing it with defaults.
      blocked.add(key)
      console.warn(`Could not restore persisted state for ${key}.`)
      return null
    }
  }

  return { load, save }
}
