import type { ApiSchemas } from '@xi/api-client'

export interface InstructionDraft {
  text: string
  submissionId: string
  // Undefined until sent. Null queues a run; a run ID delivers a follow-up.
  attemptedRun?: string | null
  modelProfile?: ApiSchemas['ModelProfile']
}

export function resolveDeliveryTarget(draft: InstructionDraft, requestedRun: string | null) {
  // Null is a recorded queue attempt and must survive a change in the current run.
  return draft.attemptedRun === undefined ? requestedRun : draft.attemptedRun
}

export function applyDeliveryOutcome(
  draft: InstructionDraft | null,
  submissionId: string,
  outcome: 'delivered' | 'rejected',
) {
  if (draft?.submissionId !== submissionId) return draft
  return outcome === 'delivered' ? null : { ...draft, attemptedRun: undefined }
}
