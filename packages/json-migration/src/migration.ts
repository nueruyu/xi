import type { z } from 'zod'
import { applyOperations, type JsonOperation } from './operations.js'
import { validateState } from './validation.js'

export interface JsonMigration {
  readonly version: number
  migrate(state: unknown): unknown
}

export function defineMigration<T, U>(
  version: number,
  source: z.ZodType<T>,
  target: z.ZodType<U>,
  upgrade: ((state: T) => unknown) | readonly JsonOperation[],
): JsonMigration {
  return {
    version,
    migrate(state) {
      const previous = validateState(source, state)
      const migrated =
        typeof upgrade === 'function' ? upgrade(previous) : applyOperations(previous, upgrade)
      return validateState(target, migrated)
    },
  }
}
