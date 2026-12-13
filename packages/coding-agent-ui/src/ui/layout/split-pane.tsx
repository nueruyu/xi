import type { CSSProperties, ReactNode } from 'react'
import { useCallback, useState } from 'react'
import { ResizeHandle } from './resize-handle.js'

const minimumSplitWidth = 800
const minimumPrimaryWidth = 420
const minimumPaneWidth = 320

export function SplitPane({
  mode,
  widthFraction,
  onWidthFractionChange,
  onCanSplitChange,
  resizeLabel,
  resizeControls,
  secondary,
  children,
}: {
  mode: 'closed' | 'split' | 'full'
  widthFraction: number
  onWidthFractionChange: (fraction: number) => void
  onCanSplitChange: (canSplit: boolean) => void
  resizeLabel: string
  resizeControls: string
  secondary: ReactNode
  children: ReactNode
}) {
  const [bodyWidth, setBodyWidth] = useState(0)
  const [dragWidth, setDragWidth] = useState<number | null>(null)
  const maxWidth = Math.max(minimumPaneWidth, bodyWidth - minimumPrimaryWidth)
  const clamp = (value: number) => Math.min(maxWidth, Math.max(minimumPaneWidth, Math.round(value)))
  const width = clamp(dragWidth ?? bodyWidth * widthFraction)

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
    setDragWidth(null)
    if (bodyWidth >= minimumSplitWidth) onWidthFractionChange(clamp(value) / bodyWidth)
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
