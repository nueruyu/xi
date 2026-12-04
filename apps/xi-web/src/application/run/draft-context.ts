import { createContext, useContext } from 'react'
import type { InstructionDrafts } from './draft'

const context = createContext<InstructionDrafts | null>(null)
export const InstructionDraftProvider = context.Provider

export function useInstructionDrafts() {
  const drafts = useContext(context)
  if (!drafts) throw new Error('Missing instruction draft provider.')
  return drafts
}
