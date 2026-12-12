import { z } from 'zod'

export const profileV0 = z.enum(['low', 'medium', 'high'])
export const draftV0 = z.strictObject({
  text: z.string(),
  submissionId: z.string(),
  attemptedRun: z.string().nullable().optional(),
})
const flatV0 = draftV0.extend({ modelProfile: profileV0.default('medium') })
const nestedV0 = z.strictObject({
  modelProfile: profileV0.default('medium'),
  draft: draftV0.nullable(),
})
const structuredV0 = z.union([nestedV0, flatV0])
export const schema = z.union([z.string(), structuredV0])

// Versioned envelopes take precedence over the historical plain-text format.
export function decodeComposer(raw: string): unknown {
  let value: unknown
  try {
    value = JSON.parse(raw)
  } catch {
    return { version: 0, state: raw }
  }
  if (value && typeof value === 'object' && 'version' in value && 'state' in value) {
    return value
  }
  const state = structuredV0.safeParse(value).success ? value : raw
  return { version: 0, state }
}
