import { createContext, useContext } from 'react'
import { useStore, type StoreApi } from 'zustand'
import type { UiPreferencesState } from './store'

const context = createContext<StoreApi<UiPreferencesState> | null>(null)
export const UiPreferencesProvider = context.Provider

export function useUiPreferences() {
  const store = useContext(context)
  if (!store) throw new Error('Missing UI preferences provider.')
  return useStore(store)
}
