import { createContext, useContext } from 'react'
import type { InstructionDraftStore } from './instruction-draft-store'

const context = createContext<InstructionDraftStore | null>(null)
export const InstructionDraftStoreProvider = context.Provider

export function useInstructionDraftStore() {
  const draftStore = useContext(context)
  if (!draftStore) throw new Error('Missing instruction draft store provider.')
  return draftStore
}
