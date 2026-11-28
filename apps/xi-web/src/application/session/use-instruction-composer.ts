import { useMemo } from 'react'
import type { Run } from '@/domain/run'
import { exceedsCodePoints } from '@/lib/text-length'
import { useSessionDraft } from './draft'
import { useInstructionDelivery } from './use-instruction-delivery'

export const instructionLimit = 100_000

export function useInstructionComposer(
  sessionId: string,
  current: Run | undefined,
  stopping: boolean,
  deleting: boolean,
  onSent: () => void,
) {
  const { draft, setText, rememberDelivery } = useSessionDraft(sessionId)
  const { send, sending, error } = useInstructionDelivery(sessionId, draft?.submissionId)
  const text = draft?.text ?? ''
  const overLimit = useMemo(() => exceedsCodePoints(text, instructionLimit), [text])
  const retrying = !sending && draft?.attemptedRun !== undefined
  const canSend = Boolean(text.trim()) && !sending && !overLimit && !deleting
  const currentRunId = stopping ? undefined : current?.id

  function submit(toCurrent: boolean) {
    if (!draft || !canSend) return
    const runId =
      draft.attemptedRun !== undefined
        ? draft.attemptedRun
        : ((toCurrent ? currentRunId : undefined) ?? null)
    rememberDelivery(draft.submissionId, runId)
    send({ draft, runId }, { onSuccess: onSent })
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
    canAddToCurrent: !sending && !retrying && currentRunId !== undefined,
    canReuseInstruction: !sending && !retrying && !deleting,
    retryIsFollowUp: typeof draft?.attemptedRun === 'string',
    error,
  }
}
