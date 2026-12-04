import { useSendingInstruction } from '@/application/queries'
import { useStore } from 'zustand'
import { useInstructionDrafts } from './draft-context'

export function useInstructionReuse(sessionId: string, deleting: boolean) {
  const drafts = useInstructionDrafts()
  const store = drafts.store(sessionId)
  const hasDraft = useStore(store, (draft) => Boolean(draft?.text))
  const retrying = useStore(store, (draft) => draft?.attemptedRun !== undefined)
  const sending = useSendingInstruction(sessionId)
  const canReuse = !deleting && !retrying && !sending
  return {
    hasDraft,
    canReuse,
    reuse(prompt: string) {
      if (canReuse) drafts.append(sessionId, prompt)
    },
  }
}
