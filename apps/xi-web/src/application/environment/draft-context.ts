import { createContext, useContext } from 'react'
import { useStore, type StoreApi } from 'zustand'
import type { EnvironmentDrafts } from './draft'

const context = createContext<StoreApi<EnvironmentDrafts> | null>(null)
export const EnvironmentDraftProvider = context.Provider

export function useEnvironmentDrafts() {
  const drafts = useContext(context)
  if (!drafts) throw new Error('Missing environment drafts provider.')
  return useStore(drafts)
}
