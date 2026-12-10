import { useCallback, useRef, useState } from 'react'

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

export function usePaneLayout(widthKey: string) {
  const [open, setOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [bodyWidth, setBodyWidth] = useState(0)
  const [preferred, setPreferred] = useState(() => readPaneFraction(widthKey))
  const [dragWidth, setDragWidth] = useState<number | null>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const origin = useRef<HTMLElement | null>(null)
  const canSplit = bodyWidth >= minimumSplitWidth
  const maxWidth = Math.max(minimumPaneWidth, bodyWidth - minimumPrimaryWidth)
  const clamp = (value: number) =>
    Math.min(maxWidth, Math.max(minimumPaneWidth, Math.round(value)))
  const width = clamp(dragWidth ?? bodyWidth * preferred)

  const measure = useCallback((node: HTMLDivElement | null) => {
    if (!node) return
    const resize = () => setBodyWidth(node.clientWidth)
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  function focusClose() {
    requestAnimationFrame(() => closeButton.current?.focus({ preventScroll: true }))
  }

  function show() {
    origin.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setOpen(true)
    focusClose()
  }

  function hide(restoreFocus = true) {
    setOpen(false)
    setExpanded(false)
    if (restoreFocus)
      requestAnimationFrame(() => {
        const target = origin.current?.isConnected ? origin.current : trigger.current
        target?.focus({ preventScroll: true })
      })
  }

  function commit(value: number) {
    const fraction = clamp(value) / bodyWidth
    setPreferred(fraction)
    try {
      localStorage.setItem(widthKey, String(fraction))
    } catch {
      // The current tab can still remember the size.
    }
  }

  return {
    open,
    focusClose,
    expanded,
    canSplit,
    measure,
    show,
    hide,
    trigger,
    closeButton,
    width,
    coversPrimary: open && (expanded || !canSplit),
    toggleExpanded: () => setExpanded((value) => !value),
    splitter: {
      value: width,
      min: minimumPaneWidth,
      max: maxWidth,
      side: 'end' as const,
      onResize: setDragWidth,
      onCommit: commit,
      onCancel: () => setDragWidth(null),
    },
  }
}
