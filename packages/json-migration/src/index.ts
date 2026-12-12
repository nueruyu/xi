import { z } from 'zod'

export interface VersionedJson<T> {
  readonly version: number
  readonly state: T
}

export interface MigrationResult<T> {
  readonly state: T
  readonly migrated: boolean
}

export type JsonMigration = (state: unknown) => unknown

export interface JsonMigrator<T> {
  readonly version: number
  migrate(document: unknown): MigrationResult<T>
  document(state: T): VersionedJson<T>
}

const envelope = z.object({ version: z.number().int().nonnegative(), state: z.unknown() })

export function defineMigration<T, U>(
  schema: z.ZodType<T>,
  upgrade: (state: T) => U,
): JsonMigration {
  return (state) => upgrade(schema.parse(state))
}

// Migration i upgrades version i to i + 1. Append revisions; never reorder them.
export function createJsonMigrator<T>(
  schema: z.ZodType<T>,
  migrations: readonly JsonMigration[],
): JsonMigrator<T> {
  const revisions = [...migrations]
  const version = revisions.length
  return {
    version,
    migrate(document) {
      const stored = envelope.parse(document)
      if (stored.version > version) {
        throw new Error(`Unsupported JSON version ${stored.version}; latest is ${version}.`)
      }
      let state = stored.state
      for (let from = stored.version; from < version; from++) {
        state = revisions[from](state)
      }
      return { state: schema.parse(state), migrated: stored.version !== version }
    },
    document(state) {
      return { version, state }
    },
  }
}
