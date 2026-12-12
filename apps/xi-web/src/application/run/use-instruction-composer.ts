import { useMemo } from 'react'
import { instructionExceedsLimit, type ModelProfile, type Run } from '@/domain/run'
import { useInstructionDeliveryQuery } from '@/application/queries'
import { useStore } from 'zustand'
import { useInstructionComposerStore } from './instruction-composer-context'

export function useInstructionComposer(
  sessionId: string,
  current: Pick<Run, 'id'> | undefined,
  stopping: boolean,
  deleting: boolean,
  onSent: () => void,
) {
  const composerStore = useInstructionComposerStore()
  const { draft, modelProfile } = useStore(composerStore.getSessionStore(sessionId))
  const { send, sending, error } = useInstructionDeliveryQuery(
    sessionId,
    draft?.submissionId,
    (id, outcome) => composerStore.recordDeliveryOutcome(sessionId, id, outcome),
  )
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => instructionExceedsLimit(text), [text])
  const retrying = !sending && draft?.attemptedRun !== undefined
  const canSend = Boolean(text.trim()) && !sending && !overLimit && !deleting
  const currentRunId = stopping ? undefined : current?.id

  function submit(toCurrent: boolean) {
    if (!draft || !canSend) return
    const attempt = composerStore.recordDeliveryAttempt(
      sessionId,
      draft.submissionId,
      toCurrent ? (currentRunId ?? null) : null,
    )
    if (attempt) send(attempt, { onSuccess: onSent })
  }

  return {
    text,
    setText: (text: string) => composerStore.setText(sessionId, text),
    submit,
    modelProfile,
    setModelProfile: (profile: ModelProfile) => composerStore.setModelProfile(sessionId, profile),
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
