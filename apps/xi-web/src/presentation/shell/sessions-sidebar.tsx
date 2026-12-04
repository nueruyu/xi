import { type ReactNode, useRef, useState, useSyncExternalStore } from 'react'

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
  const offset = useRef(0)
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
        <div
          className="sidebar-resizer"
          role="separator"
          tabIndex={0}
          aria-label="Resize sessions sidebar"
          aria-controls="sessions-sidebar"
          aria-orientation="vertical"
          aria-valuemin={minWidth}
          aria-valuemax={limit}
          aria-valuenow={width}
          aria-valuetext={width + ' pixels'}
          onPointerDown={(event) => {
            if (!event.isPrimary || event.button !== 0) return
            offset.current = event.clientX - width
            event.currentTarget.setPointerCapture(event.pointerId)
          }}
          onPointerMove={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId))
              setDragWidth(bounded(event.clientX - offset.current))
          }}
          onPointerUp={(event) => {
            if (event.currentTarget.hasPointerCapture(event.pointerId)) {
              commit(event.clientX - offset.current)
              event.currentTarget.releasePointerCapture(event.pointerId)
            }
          }}
          onLostPointerCapture={() => setDragWidth(null)}
          onKeyDown={(event) => {
            let next: number
            switch (event.key) {
              case 'ArrowLeft':
                next = width - 16
                break
              case 'ArrowRight':
                next = width + 16
                break
              case 'Home':
                next = minWidth
                break
              case 'End':
                next = limit
                break
              default:
                return
            }
            event.preventDefault()
            commit(next)
          }}
        />
      )}
    </aside>
  )
}
