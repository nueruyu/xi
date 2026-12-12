import type { z } from 'zod'

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function assertPreserved(input: unknown, output: unknown, path: string): void {
  // Undefined is not JSON data; optional fields may receive defaults.
  if (input === undefined || Object.is(input, output)) return

  if (Array.isArray(input) && Array.isArray(output) && input.length === output.length) {
    input.forEach((value: unknown, index) => {
      assertPreserved(value, output[index], `${path}[${index}]`)
    })
    return
  }

  if (isRecord(input) && isRecord(output)) {
    for (const [key, value] of Object.entries(input)) {
      if (value === undefined) continue
      const child = `${path}.${key}`
      if (!Object.hasOwn(output, key)) {
        throw new Error(`Schema validation removed data at ${child}.`)
      }
      assertPreserved(value, output[key], child)
    }
    return
  }

  throw new Error(`Schema validation changed data at ${path}.`)
}

export function validateState<T>(schema: z.ZodType<T>, state: unknown): T {
  const parsed = schema.parse(state)
  assertPreserved(state, parsed, '$')
  return parsed
}
