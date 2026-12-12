import { useSendingInstruction } from '@/application/queries'
import { useStore } from 'zustand'
import { useInstructionComposerStore } from './instruction-composer-context'

export function useInstructionReuse(sessionId: string, deleting: boolean) {
  const composerStore = useInstructionComposerStore()
  const store = composerStore.getSessionStore(sessionId)
  const hasDraft = useStore(store, (state) => Boolean(state.draft?.text))
  const retrying = useStore(store, (state) => state.draft?.attemptedRun !== undefined)
  const sending = useSendingInstruction(sessionId)
  const canReuse = !deleting && !retrying && !sending
  return {
    hasDraft,
    canReuse,
    reuse(prompt: string) {
      if (canReuse) composerStore.append(sessionId, prompt)
    },
  }
}
