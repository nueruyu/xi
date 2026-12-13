import { useStore } from 'zustand'
import { createStore } from 'zustand/vanilla'

export const inspectorTabs = {
  summary: 'Summary',
  changes: 'Changes',
  usage: 'Usage',
  settings: 'Settings',
  input: 'Input',
  output: 'Output',
} as const

type InspectorTab = keyof typeof inspectorTabs
type InspectorTarget =
  | { kind: 'session' }
  | { kind: 'run'; id: string; number: number }
  | { kind: 'inference'; id: string; number: number; modelRequestId: number }
  | { kind: 'tool'; id: string; number: number; callId: string; executionId: string }

const availableTabs: Record<InspectorTarget['kind'], readonly InspectorTab[]> = {
  session: ['summary', 'changes', 'usage', 'settings'],
  run: ['summary', 'changes', 'usage'],
  inference: ['summary'],
  tool: ['summary', 'input', 'output'],
}

function validTab(kind: InspectorTarget['kind'], tab: InspectorTab): InspectorTab {
  return availableTabs[kind].includes(tab) ? tab : 'summary'
}

type InspectorSelection = {
  target: InspectorTarget
  tab: InspectorTab
  setTab: (tab: InspectorTab) => void
  inspectRun: (id: string, number: number, tab?: InspectorTab) => void
  inspectTool: (id: string, number: number, callId: string, executionId: string) => void
  inspectInference: (id: string, number: number, modelRequestId: number) => void
  inspectSession: () => void
}

export function createInspectorStore() {
  return createStore<InspectorSelection>()((set) => ({
    target: { kind: 'session' },
    tab: 'summary',
    setTab: (tab) => set((current) => ({ tab: validTab(current.target.kind, tab) })),
    inspectRun: (id, number, tab) =>
      set((current) => ({
        target: { kind: 'run', id, number },
        tab: validTab('run', tab ?? current.tab),
      })),
    inspectTool: (id, number, callId, executionId) =>
      set({ target: { kind: 'tool', id, number, callId, executionId }, tab: 'summary' }),
    inspectInference: (id, number, modelRequestId) =>
      set({ target: { kind: 'inference', id, number, modelRequestId }, tab: 'summary' }),
    inspectSession: () =>
      set((current) => ({ target: { kind: 'session' }, tab: validTab('session', current.tab) })),
  }))
}

export function useInspector(store: ReturnType<typeof createInspectorStore>) {
  return useStore(store)
}
