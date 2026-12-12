import type { z } from 'zod'
import { applyOperations, type JsonOperation } from './operations.js'

export type JsonMigration = (state: unknown) => unknown

export function defineMigration<T, U>(
  source: z.ZodType<T>,
  target: z.ZodType<U>,
  upgrade: ((state: T) => unknown) | readonly JsonOperation[],
): JsonMigration {
  return (state) => {
    const previous = source.parse(state)
    const migrated =
      typeof upgrade === 'function' ? upgrade(previous) : applyOperations(previous, upgrade)
    return target.parse(migrated)
  }
}
