import type { ApiSchemas } from '@xi/api-client'

export interface InstructionDraft {
  text: string
  submissionId: string
  // Undefined until sent. Null queues a run; a run ID delivers a follow-up.
  attemptedRun?: string | null
  // This selection is frozen along with the text once delivery is attempted.
  modelProfile?: ApiSchemas['ModelProfile']
}

export function resolveDeliveryTarget(draft: InstructionDraft, requestedRun: string | null) {
  // Null is a recorded queue attempt and must survive a change in the current run.
  return draft.attemptedRun === undefined ? requestedRun : draft.attemptedRun
}
