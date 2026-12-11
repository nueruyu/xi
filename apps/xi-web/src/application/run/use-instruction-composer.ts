import { useMemo, useState } from 'react'
import { instructionExceedsLimit, type Run } from '@/domain/run'
import { useInstructionDeliveryQuery } from '@/application/queries'
import { useStore } from 'zustand'
import { resolveDeliveryTarget, type InstructionDraft } from './instruction-draft'
import { useInstructionDraftStore } from './instruction-draft-context'

export function useInstructionComposer(
  sessionId: string,
  current: Pick<Run, 'id'> | undefined,
  stopping: boolean,
  deleting: boolean,
  onSent: () => void,
) {
  const draftStore = useInstructionDraftStore()
  const draft = useStore(draftStore.getSessionStore(sessionId))
  const [selectedProfile, setModelProfile] = useState<
    NonNullable<InstructionDraft['modelProfile']>
  >(() => draft?.modelProfile ?? 'medium')
  const modelProfile =
    draft?.attemptedRun === null ? (draft.modelProfile ?? 'medium') : selectedProfile
  const { send, sending, error } = useInstructionDeliveryQuery(
    sessionId,
    draft?.submissionId,
    (id, outcome) => draftStore.recordDeliveryOutcome(sessionId, id, outcome),
  )
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => instructionExceedsLimit(text), [text])
  const retrying = !sending && draft?.attemptedRun !== undefined
  const canSend = Boolean(text.trim()) && !sending && !overLimit && !deleting
  const currentRunId = stopping ? undefined : current?.id

  function submit(toCurrent: boolean) {
    if (!draft || !canSend) return
    const runId = resolveDeliveryTarget(draft, toCurrent ? (currentRunId ?? null) : null)
    const profile = runId === null ? modelProfile : undefined
    draftStore.recordDeliveryAttempt(sessionId, draft.submissionId, runId, profile)
    send({ draft: { ...draft, modelProfile: profile }, runId }, { onSuccess: onSent })
  }

  return {
    text,
    setText: (text: string) => draftStore.setText(sessionId, text),
    submit,
    modelProfile,
    setModelProfile,
    canSend,
    sending,
    retrying,
    overLimit,
    deleting,
    canAddToCurrent: !sending && !retrying && currentRunId !== undefined,
    retryIsFollowUp: typeof draft?.attemptedRun === 'string',
    error,
  }
}
