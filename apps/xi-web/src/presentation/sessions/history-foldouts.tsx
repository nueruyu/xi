import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'

type HistoryFoldoutKey = `run-${string}` | `event-${number}` | `usage-${string}` | 'session-usage'

interface Foldouts {
  open: ReadonlySet<HistoryFoldoutKey>
  set: (key: HistoryFoldoutKey, open: boolean) => void
}

const context = createContext<Foldouts | null>(null)

export function HistoryFoldouts({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<ReadonlySet<HistoryFoldoutKey>>(() => new Set())
  const value = useMemo<Foldouts>(
    () => ({
      open,
      set: (key, expanded) =>
        setOpen((current) => {
          if (current.has(key) === expanded) return current
          const next = new Set(current)
          if (expanded) next.add(key)
          else next.delete(key)
          return next
        }),
    }),
    [open],
  )
  return <context.Provider value={value}>{children}</context.Provider>
}

export function useHistoryFoldout(key: HistoryFoldoutKey, initiallyOpen = false) {
  const foldouts = useContext(context)
  const [local, setLocal] = useState(initiallyOpen)
  return {
    open: foldouts ? foldouts.open.has(key) : local,
    onToggle: ({ currentTarget }: React.ToggleEvent<HTMLDetailsElement>) => {
      if (foldouts) foldouts.set(key, currentTarget.open)
      else setLocal(currentTarget.open)
    },
  }
}

export function useOpenRunActivity(runId: string) {
  const foldouts = useContext(context)
  const prefix = `run-activity-${runId}-`
  return foldouts ? [...foldouts.open].some((key) => key.startsWith(prefix)) : false
}
