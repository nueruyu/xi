import { useSendingInstruction } from '@/application/queries'
import { useStore } from 'zustand'
import { useInstructionDraftStore } from './instruction-draft-context'

export function useInstructionReuse(sessionId: string, deleting: boolean) {
  const draftStore = useInstructionDraftStore()
  const store = draftStore.getSessionStore(sessionId)
  const hasDraft = useStore(store, (draft) => Boolean(draft?.text))
  const retrying = useStore(store, (draft) => draft?.attemptedRun !== undefined)
  const sending = useSendingInstruction(sessionId)
  const canReuse = !deleting && !retrying && !sending
  return {
    hasDraft,
    canReuse,
    reuse(prompt: string) {
      if (canReuse) draftStore.append(sessionId, prompt)
    },
  }
}
