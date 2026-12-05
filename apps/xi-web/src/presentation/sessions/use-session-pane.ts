import { useCallback, useRef, useState } from 'react'

export const sessionPaneTabs = {
  changes: 'Changes',
  usage: 'Usage',
  settings: 'Settings',
} as const

type SessionPaneTab = keyof typeof sessionPaneTabs

const minimumSplitWidth = 800
const minimumConversationWidth = 420
const minimumDetailsWidth = 320
const defaultDetailsFraction = 0.46
const widthKey = 'xi.session-details-width'

function readDetailsFraction() {
  try {
    const value = Number(localStorage.getItem(widthKey))
    if (value > 0 && value < 1) return value
  } catch {
    // The current tab can still remember the size.
  }
  return defaultDetailsFraction
}

export function useSessionPane() {
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState<SessionPaneTab>('changes')
  const [expanded, setExpanded] = useState(false)
  const [bodyWidth, setBodyWidth] = useState(0)
  const [preferred, setPreferred] = useState(readDetailsFraction)
  const [dragWidth, setDragWidth] = useState<number | null>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const origin = useRef<HTMLElement | null>(null)
  const canSplit = bodyWidth >= minimumSplitWidth
  const maxWidth = Math.max(minimumDetailsWidth, bodyWidth - minimumConversationWidth)
  const clamp = (value: number) =>
    Math.min(maxWidth, Math.max(minimumDetailsWidth, Math.round(value)))
  const width = clamp(dragWidth ?? bodyWidth * preferred)

  const measure = useCallback((node: HTMLDivElement | null) => {
    if (!node) return
    const resize = () => setBodyWidth(node.clientWidth)
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  function show(next: SessionPaneTab = tab) {
    origin.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setTab(next)
    setOpen(true)
    requestAnimationFrame(() => closeButton.current?.focus({ preventScroll: true }))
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
    tab,
    setTab,
    expanded,
    canSplit,
    measure,
    show,
    hide,
    trigger,
    closeButton,
    width,
    coversConversation: open && (expanded || !canSplit),
    toggleExpanded: () => setExpanded((value) => !value),
    splitter: {
      value: width,
      min: minimumDetailsWidth,
      max: maxWidth,
      side: 'end' as const,
      onResize: setDragWidth,
      onCommit: commit,
      onCancel: () => setDragWidth(null),
    },
  }
}
