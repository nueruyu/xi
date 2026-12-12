import { createJsonMigrator, defineMigration } from 'json-migration'
import { z } from 'zod'

const profileV0 = z.enum(['low', 'medium', 'high'])
const draftV0 = z.object({
  text: z.string(),
  submissionId: z.string(),
  attemptedRun: z.string().nullable().optional(),
})
const flatV0 = draftV0.extend({ modelProfile: profileV0.default('medium') })
const nestedV0 = z.object({
  modelProfile: profileV0.default('medium'),
  draft: draftV0.nullable(),
})
const v0 = z.union([z.string(), nestedV0, flatV0])
const v1 = z.object({
  modelProfile: profileV0,
  draft: draftV0.extend({ text: z.string().min(1) }).nullable(),
})

function nonemptyDraft(draft: z.infer<typeof draftV0> | null) {
  if (!draft?.text) return null
  const { text, submissionId, attemptedRun } = draft
  return { text, submissionId, attemptedRun }
}

export function composerMigrator(newSubmissionId: () => string) {
  return createJsonMigrator(v1, [
    defineMigration(v0, (state) => {
      if (typeof state === 'string') {
        return {
          modelProfile: 'medium',
          draft: state ? { text: state, submissionId: newSubmissionId() } : null,
        }
      }
      return {
        modelProfile: state.modelProfile,
        draft: nonemptyDraft('draft' in state ? state.draft : state),
      }
    }),
  ])
}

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
