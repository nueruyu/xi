import { useStore } from 'zustand'
import { createStore } from 'zustand/vanilla'

export const inspectorTabs = {
  summary: 'Summary',
  changes: 'Changes',
  usage: 'Usage',
  settings: 'Settings',
} as const

type InspectorTab = keyof typeof inspectorTabs
type InspectorTarget = { kind: 'session' } | { kind: 'run'; id: string; number: number }
type InspectorSelection = {
  target: InspectorTarget
  tab: InspectorTab
  setTab: (tab: InspectorTab) => void
  inspectRun: (id: string, number: number, tab?: InspectorTab) => void
  inspectSession: () => void
}

export function createInspectorStore() {
  return createStore<InspectorSelection>()((set) => ({
    target: { kind: 'session' },
    tab: 'summary',
    setTab: (tab) =>
      set((current) => ({
        tab: current.target.kind === 'run' && tab === 'settings' ? 'summary' : tab,
      })),
    inspectRun: (id, number, tab) =>
      set((current) => {
        const next = tab ?? current.tab
        return {
          target: { kind: 'run', id, number },
          tab: next === 'settings' ? 'summary' : next,
        }
      }),
    inspectSession: () => set({ target: { kind: 'session' } }),
  }))
}

export function useInspector(store: ReturnType<typeof createInspectorStore>) {
  return useStore(store)
}
