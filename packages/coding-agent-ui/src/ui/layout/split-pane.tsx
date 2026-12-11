import type { CSSProperties, ReactNode } from 'react'
import { useCallback, useState } from 'react'
import { ResizeHandle } from './resize-handle.js'

const minimumSplitWidth = 800
const minimumPrimaryWidth = 420
const minimumPaneWidth = 320
const defaultPaneFraction = 0.46

function readPaneFraction(widthKey: string) {
  try {
    const value = Number(localStorage.getItem(widthKey))
    if (value > 0 && value < 1) return value
  } catch {
    // The current tab can still remember the size.
  }
  return defaultPaneFraction
}

export function SplitPane({
  mode,
  widthKey,
  onCanSplitChange,
  resizeLabel,
  resizeControls,
  secondary,
  children,
}: {
  mode: 'closed' | 'split' | 'full'
  widthKey: string
  onCanSplitChange: (canSplit: boolean) => void
  resizeLabel: string
  resizeControls: string
  secondary: ReactNode
  children: ReactNode
}) {
  const [bodyWidth, setBodyWidth] = useState(0)
  const [preferred, setPreferred] = useState(() => readPaneFraction(widthKey))
  const [dragWidth, setDragWidth] = useState<number | null>(null)
  const maxWidth = Math.max(minimumPaneWidth, bodyWidth - minimumPrimaryWidth)
  const clamp = (value: number) => Math.min(maxWidth, Math.max(minimumPaneWidth, Math.round(value)))
  const width = clamp(dragWidth ?? bodyWidth * preferred)

  const measure = useCallback(
    (node: HTMLDivElement | null) => {
      if (!node) return
      const resize = () => {
        setBodyWidth(node.clientWidth)
        onCanSplitChange(node.clientWidth >= minimumSplitWidth)
      }
      resize()
      const observer = new ResizeObserver(resize)
      observer.observe(node)
      return () => observer.disconnect()
    },
    [onCanSplitChange],
  )

  function commit(value: number) {
    const fraction = clamp(value) / bodyWidth
    setPreferred(fraction)
    setDragWidth(null)
    try {
      localStorage.setItem(widthKey, String(fraction))
    } catch {
      // The current tab can still remember the size.
    }
  }

  return (
    <div
      ref={measure}
      data-slot="split-pane"
      data-mode={mode}
      className="ui-split-pane"
      style={{ '--split-pane-size': width + 'px' } as CSSProperties}
    >
      <div data-slot="split-pane-primary" inert={mode === 'full'}>
        {children}
      </div>
      {mode === 'split' && (
        <ResizeHandle
          aria-label={resizeLabel}
          aria-controls={resizeControls}
          value={width}
          min={minimumPaneWidth}
          max={maxWidth}
          side="end"
          onResize={setDragWidth}
          onCommit={commit}
          onCancel={() => setDragWidth(null)}
        />
      )}
      <div data-slot="split-pane-secondary" hidden={mode === 'closed'}>
        {secondary}
      </div>
    </div>
  )
}
