import { defineMigration } from 'json-migration'
import { z } from 'zod'
import { draftV0, profileV0, schema as previousSchema } from './v000'

export const schema = z.strictObject({
  modelProfile: profileV0,
  draft: draftV0.extend({ text: z.string().min(1) }).nullable(),
})

function nonemptyDraft(draft: z.infer<typeof draftV0> | null) {
  if (!draft?.text) return null
  const { text, submissionId, attemptedRun } = draft
  return { text, submissionId, attemptedRun }
}

export function migration(newSubmissionId: () => string) {
  return defineMigration(1, previousSchema, schema, (state) => {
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
  })
}
