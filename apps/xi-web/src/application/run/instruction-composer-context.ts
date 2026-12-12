import { createContext, useContext } from 'react'
import type { InstructionComposerStore } from './instruction-composer-store'

const context = createContext<InstructionComposerStore | null>(null)
export const InstructionComposerStoreProvider = context.Provider

export function useInstructionComposerStore() {
  const composerStore = useContext(context)
  if (!composerStore) throw new Error('Missing instruction composer store provider.')
  return composerStore
}
