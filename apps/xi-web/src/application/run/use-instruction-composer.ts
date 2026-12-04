import { useMemo } from 'react'
import { instructionExceedsLimit, type Run } from '@/domain/run'
import { useInstructionDeliveryQuery } from '@/application/queries'
import { useStore } from 'zustand'
import { deliveryTarget } from './instruction-draft'
import { useInstructionDrafts } from './draft-context'

export function useInstructionComposer(
  sessionId: string,
  current: Pick<Run, 'id'> | undefined,
  stopping: boolean,
  deleting: boolean,
  onSent: () => void,
) {
  const drafts = useInstructionDrafts()
  const draft = useStore(drafts.store(sessionId))
  const { send, sending, error } = useInstructionDeliveryQuery(
    sessionId,
    draft?.submissionId,
    (id, outcome) => drafts.settle(sessionId, id, outcome),
  )
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => instructionExceedsLimit(text), [text])
  const retrying = !sending && draft?.attemptedRun !== undefined
  const canSend = Boolean(text.trim()) && !sending && !overLimit && !deleting
  const currentRunId = stopping ? undefined : current?.id

  function submit(toCurrent: boolean) {
    if (!draft || !canSend) return
    const runId = deliveryTarget(draft, toCurrent ? (currentRunId ?? null) : null)
    drafts.rememberDelivery(sessionId, draft.submissionId, runId)
    send({ draft, runId }, { onSuccess: onSent })
  }

  return {
    text,
    setText: (text: string) => drafts.setText(sessionId, text),
    submit,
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
