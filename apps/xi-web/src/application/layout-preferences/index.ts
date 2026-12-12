import { createContext, useContext } from 'react'
import { createStore, useStore, type StoreApi } from 'zustand'

interface LayoutPreferences {
  inspectorOpen: boolean
  setInspectorOpen: (open: boolean) => void
}

export function createLayoutPreferencesStore(inspectorOpen = false) {
  return createStore<LayoutPreferences>()((set) => ({
    inspectorOpen,
    setInspectorOpen: (open) => set({ inspectorOpen: open }),
  }))
}

const context = createContext<StoreApi<LayoutPreferences> | null>(null)
export const LayoutPreferencesProvider = context.Provider

export function useLayoutPreferences() {
  const store = useContext(context)
  if (!store) throw new Error('Missing layout preferences provider.')
  return useStore(store)
}
