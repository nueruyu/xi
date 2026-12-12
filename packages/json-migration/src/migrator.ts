import { z } from 'zod'
import type { JsonMigration } from './migration.js'
import { validateState } from './validation.js'

export interface VersionedJson<T> {
  readonly version: number
  readonly state: T
}

export interface MigrationResult<T> {
  readonly state: T
  readonly migrated: boolean
}

export interface JsonMigrator<T> {
  readonly version: number
  migrate(document: unknown): MigrationResult<T>
  document(state: T): VersionedJson<T>
}

const envelope = z.strictObject({ version: z.number().int().nonnegative(), state: z.unknown() })

function registerMigrations(version: number, migrations: readonly JsonMigration[]) {
  if (!Number.isSafeInteger(version) || version < 0) {
    throw new Error(`Invalid latest JSON version: ${version}.`)
  }
  const revisions = new Map<number, JsonMigration>()
  for (const migration of migrations) {
    const target = migration.version
    if (!Number.isSafeInteger(target) || target < 1 || target > version) {
      throw new Error(`Invalid JSON migration version: ${target}.`)
    }
    if (revisions.has(target)) throw new Error(`Duplicate JSON migration version: ${target}.`)
    revisions.set(target, migration)
  }
  for (let target = 1; target <= version; target++) {
    if (!revisions.has(target)) throw new Error(`Missing JSON migration version: ${target}.`)
  }
  return revisions
}

// Each migration's version identifies its target, not its position in an array.
export function createJsonMigrator<T>(
  version: number,
  schema: z.ZodType<T>,
  migrations: readonly JsonMigration[],
): JsonMigrator<T> {
  const revisions = registerMigrations(version, migrations)
  return {
    version,
    migrate(document) {
      const stored = envelope.parse(document)
      if (stored.version > version) {
        throw new Error(`Unsupported JSON version ${stored.version}; latest is ${version}.`)
      }
      let state = stored.state
      for (let target = stored.version + 1; target <= version; target++) {
        state = revisions.get(target)!.migrate(state)
      }
      return { state: validateState(schema, state), migrated: stored.version !== version }
    },
    document(state) {
      return { version, state: validateState(schema, state) }
    },
  }
}
