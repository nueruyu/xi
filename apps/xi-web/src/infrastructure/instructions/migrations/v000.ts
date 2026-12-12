import { z } from 'zod'

export const profileV0 = z.enum(['low', 'medium', 'high'])
export const draftV0 = z.object({
  text: z.string(),
  submissionId: z.string(),
  attemptedRun: z.string().nullable().optional(),
})
const flatV0 = draftV0.extend({ modelProfile: profileV0.default('medium') })
const nestedV0 = z.object({
  modelProfile: profileV0.default('medium'),
  draft: draftV0.nullable(),
})
export const schema = z.union([z.string(), nestedV0, flatV0])
// Before versioning, the key held either literal prompt text or one of two JSON shapes.
export function decodeComposer(raw: string): unknown {
  let value: unknown
  try {
    value = JSON.parse(raw)
  } catch {
    return { version: 0, state: raw }
  }
  if (value && typeof value === 'object') {
    if ('version' in value && 'state' in value) return value
    if ('draft' in value || 'submissionId' in value) return { version: 0, state: value }
  }
  return { version: 0, state: raw }
}
