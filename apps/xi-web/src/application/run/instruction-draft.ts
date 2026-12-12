export interface InstructionDraft {
  readonly text: string
  readonly submissionId: string
  // Undefined until sent. Null queues a run; a run ID delivers a follow-up.
  readonly attemptedRun?: string | null
}

export function resolveDeliveryTarget(draft: InstructionDraft, requestedRun: string | null) {
  // Null is a recorded queue attempt and must survive a change in the current run.
  return draft.attemptedRun === undefined ? requestedRun : draft.attemptedRun
}
