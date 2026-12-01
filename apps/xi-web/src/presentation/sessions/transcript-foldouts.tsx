import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'

type TranscriptFoldoutKey = `event-${number}` | `usage-${string}` | 'session-usage'

interface Foldouts {
  open: ReadonlySet<TranscriptFoldoutKey>
  set: (key: TranscriptFoldoutKey, open: boolean) => void
}

const context = createContext<Foldouts | null>(null)

export function TranscriptFoldouts({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState<ReadonlySet<TranscriptFoldoutKey>>(() => new Set())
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

export function useTranscriptFoldout(key: TranscriptFoldoutKey) {
  const foldouts = useContext(context)
  const [local, setLocal] = useState(false)
  return {
    open: foldouts ? foldouts.open.has(key) : local,
    onToggle: ({ currentTarget }: React.ToggleEvent<HTMLDetailsElement>) => {
      if (foldouts) foldouts.set(key, currentTarget.open)
      else setLocal(currentTarget.open)
    },
  }
}
