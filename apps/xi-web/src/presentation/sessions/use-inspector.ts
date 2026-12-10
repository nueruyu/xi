import { useState } from 'react'

export const inspectorTabs = {
  summary: 'Summary',
  changes: 'Changes',
  usage: 'Usage',
  settings: 'Settings',
} as const

type InspectorTab = keyof typeof inspectorTabs
type InspectorTarget = { kind: 'session' } | { kind: 'run'; id: string; number: number }
type InspectorSelection = { target: InspectorTarget; tab: InspectorTab }

export function useInspector() {
  const [selection, setSelection] = useState<InspectorSelection>({
    target: { kind: 'session' },
    tab: 'summary',
  })

  function setTab(tab: InspectorTab) {
    setSelection((current) => ({
      ...current,
      tab: current.target.kind === 'run' && tab === 'settings' ? 'summary' : tab,
    }))
  }

  function inspectRun(id: string, number: number, tab?: InspectorTab) {
    setSelection((current) => {
      const next = tab ?? current.tab
      return {
        target: { kind: 'run', id, number },
        tab: next === 'settings' ? 'summary' : next,
      }
    })
  }

  function inspectSession() {
    setSelection((current) => ({ ...current, target: { kind: 'session' } }))
  }

  return { ...selection, setTab, inspectRun, inspectSession }
}
