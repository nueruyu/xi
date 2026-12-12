import type { z } from 'zod'
import { validateState } from './validation.js'

export type JsonValue =
  | string
  | number
  | boolean
  | null
  | readonly JsonValue[]
  | { readonly [key: string]: JsonValue }

export type JsonOperation = (value: unknown) => unknown

function requireObject(value: unknown): Record<string, unknown> {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    throw new Error('Expected a JSON object.')
  }
  const prototype: unknown = Object.getPrototypeOf(value)
  if (prototype !== Object.prototype && prototype !== null) {
    throw new Error('Expected a JSON object.')
  }
  return value as Record<string, unknown>
}

export function applyOperations(value: unknown, operations: readonly JsonOperation[]): unknown {
  return operations.reduce<unknown>((current, operation) => operation(current), value)
}

export function renameProperty(from: string, to: string): JsonOperation {
  return (value) => {
    const object = requireObject(value)
    if (from === to || !Object.hasOwn(object, from)) return object
    if (Object.hasOwn(object, to)) {
      throw new Error(`Cannot rename ${from} to existing property ${to}.`)
    }
    const { [from]: moved, ...rest } = object
    return { ...rest, [to]: moved }
  }
}

export function removeProperty(key: string): JsonOperation {
  return (value) => {
    const object = requireObject(value)
    const { [key]: _removed, ...rest } = object
    return rest
  }
}

export function addProperty(key: string, initial: JsonValue): JsonOperation {
  const serialized = JSON.stringify(initial)
  return (value) => {
    const object = requireObject(value)
    if (Object.hasOwn(object, key)) return object
    const added: unknown = JSON.parse(serialized)
    return { ...object, [key]: added }
  }
}

export function atProperty(key: string, ...operations: JsonOperation[]): JsonOperation {
  return (value) => {
    const object = requireObject(value)
    if (!Object.hasOwn(object, key)) throw new Error(`Missing property ${key}.`)
    return { ...object, [key]: applyOperations(object[key], operations) }
  }
}

export function eachItem(...operations: JsonOperation[]): JsonOperation {
  return (value) => {
    if (!Array.isArray(value)) throw new Error('Expected a JSON array.')
    return value.map((item: unknown) => applyOperations(item, operations))
  }
}

export function eachProperty(...operations: JsonOperation[]): JsonOperation {
  return (value) => {
    const entries = Object.entries(requireObject(value))
    const migrated = entries.map(([key, item]) => [key, applyOperations(item, operations)])
    return Object.fromEntries(migrated)
  }
}

export function transform<T>(schema: z.ZodType<T>, convert: (value: T) => unknown): JsonOperation {
  return (value) => convert(validateState(schema, value))
}
