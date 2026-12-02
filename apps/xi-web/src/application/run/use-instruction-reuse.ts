import { useIsMutating } from '@tanstack/react-query'
import { appendToDraft, useDraftSelector } from './draft'
import { instructionMutationKey } from './use-instruction-delivery'

export function useInstructionReuse(sessionId: string, deleting: boolean) {
  const hasDraft = useDraftSelector(sessionId, (draft) => Boolean(draft?.text))
  const retrying = useDraftSelector(sessionId, (draft) => draft?.attemptedRun !== undefined)
  const sending = useIsMutating({ mutationKey: instructionMutationKey(sessionId), exact: true }) > 0
  const canReuse = !deleting && !retrying && !sending
  return {
    hasDraft,
    canReuse,
    reuse(prompt: string) {
      if (canReuse) appendToDraft(sessionId, prompt)
    },
  }
}
