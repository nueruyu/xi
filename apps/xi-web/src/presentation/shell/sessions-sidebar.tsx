import { type ReactNode, useState, useSyncExternalStore } from 'react'
import { ResizeHandle } from 'coding-agent-ui'

const defaultWidth = 252
const minWidth = 200
const maxWidth = 480
const storageKey = 'xi.sidebar-width'

function readWidth() {
  try {
    const width = Number(localStorage.getItem(storageKey))
    if (Number.isInteger(width) && width >= minWidth && width <= maxWidth) return width
  } catch {
    // Storage is optional.
  }
  return defaultWidth
}

function subscribeResize(listener: () => void) {
  window.addEventListener('resize', listener)
  return () => window.removeEventListener('resize', listener)
}

function availableWidth() {
  return Math.max(minWidth, Math.min(maxWidth, window.innerWidth - 420))
}

export function SessionsSidebar({ mobile, children }: { mobile: boolean; children: ReactNode }) {
  const [preferred, setPreferred] = useState(readWidth)
  const [dragWidth, setDragWidth] = useState<number | null>(null)
  const limit = useSyncExternalStore(subscribeResize, availableWidth)
  const width = Math.min(dragWidth ?? preferred, limit)
  const bounded = (value: number) => Math.max(minWidth, Math.min(limit, Math.round(value)))

  function commit(value: number) {
    const next = bounded(value)
    setPreferred(next)
    setDragWidth(null)
    try {
      localStorage.setItem(storageKey, String(next))
    } catch {
      // Keep the preference for this tab.
    }
  }

  return (
    <aside
      className="sidebar"
      id="sessions-sidebar"
      aria-label="Sessions sidebar"
      style={{ width: mobile ? undefined : width }}
    >
      {children}
      {!mobile && (
        <ResizeHandle
          className="sidebar-resizer"
          aria-label="Resize sessions sidebar"
          aria-controls="sessions-sidebar"
          side="start"
          value={width}
          min={minWidth}
          max={limit}
          onResize={setDragWidth}
          onCommit={commit}
          onCancel={() => setDragWidth(null)}
        />
      )}
    </aside>
  )
}
