import { useSendingInstruction } from '@/application/queries'
import { appendToDraft, useDraftSelector } from './draft'

export function useInstructionReuse(sessionId: string, deleting: boolean) {
  const hasDraft = useDraftSelector(sessionId, (draft) => Boolean(draft?.text))
  const retrying = useDraftSelector(sessionId, (draft) => draft?.attemptedRun !== undefined)
  const sending = useSendingInstruction(sessionId)
  const canReuse = !deleting && !retrying && !sending
  return {
    hasDraft,
    canReuse,
    reuse(prompt: string) {
      if (canReuse) appendToDraft(sessionId, prompt)
    },
  }
}
