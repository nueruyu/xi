import { useMemo } from 'react'
import type { Run } from '@/domain/run'
import { exceedsCodePoints } from '@/lib/text-length'
import { useSessionDraft } from './draft'
import { UnconfirmedDelivery } from './gateway'
import { useSendFollowUp, useSendMessage } from './hooks'

export const instructionLimit = 100_000

export function useInstructionComposer(
  sessionId: string,
  current: Run | undefined,
  stopping: boolean,
  deleting: boolean,
  onSent: () => void,
) {
  const send = useSendMessage(sessionId)
  const followUp = useSendFollowUp(sessionId)
  const { draft, setText, clear, rememberDelivery, releaseDelivery } = useSessionDraft(sessionId)
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => exceedsCodePoints(text, instructionLimit), [text])
  const sending = send.isPending || followUp.isPending
  const retrying = draft?.attemptedRun !== undefined
  const canSend = Boolean(text.trim()) && !sending && !overLimit && !deleting
  const currentRunId = stopping ? undefined : current?.id
  const deliveryError =
    (send.variables?.submissionId === draft?.submissionId && send.error) ||
    (followUp.variables?.draft.submissionId === draft?.submissionId && followUp.error)

  function submit(toCurrent: boolean) {
    if (!draft || !canSend) return
    const runId =
      draft.attemptedRun !== undefined
        ? draft.attemptedRun
        : ((toCurrent ? currentRunId : undefined) ?? null)
    const onSuccess = () => {
      clear(draft.submissionId)
      onSent()
    }
    const onError = (error: Error) => {
      if (!(error instanceof UnconfirmedDelivery)) releaseDelivery(draft.submissionId)
    }
    rememberDelivery(draft, runId)
    if (runId !== null) {
      send.reset()
      followUp.mutate({ runId, draft }, { onSuccess, onError })
    } else {
      followUp.reset()
      send.mutate(draft, { onSuccess, onError })
    }
  }

  function append(prompt: string) {
    if (!sending && !retrying && !deleting) setText(text ? text + '\n\n' + prompt : prompt)
  }

  return {
    text,
    setText,
    append,
    submit,
    canSend,
    sending,
    retrying,
    overLimit,
    deleting,
    canAddToCurrent: !retrying && currentRunId !== undefined,
    canReuseInstruction: !sending && !retrying && !deleting,
    retryIsFollowUp: typeof draft?.attemptedRun === 'string',
    error: deliveryError ? deliveryError.message : undefined,
  }
}
