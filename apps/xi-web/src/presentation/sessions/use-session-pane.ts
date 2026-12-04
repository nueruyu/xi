import { useCallback, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react'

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
const resizeStep = 16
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
  const drag = useRef<{ x: number; width: number }>(null)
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

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (!event.isPrimary || event.button !== 0) return
    drag.current = { x: event.clientX, width }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    if (drag.current && event.currentTarget.hasPointerCapture(event.pointerId))
      setDragWidth(clamp(drag.current.width + drag.current.x - event.clientX))
  }

  function onPointerUp(event: PointerEvent<HTMLDivElement>) {
    if (drag.current && event.currentTarget.hasPointerCapture(event.pointerId)) {
      commit(drag.current.width + drag.current.x - event.clientX)
      event.currentTarget.releasePointerCapture(event.pointerId)
    }
  }

  function onLostPointerCapture() {
    drag.current = null
    setDragWidth(null)
  }

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const next = {
      ArrowLeft: width + resizeStep,
      ArrowRight: width - resizeStep,
      Home: minimumDetailsWidth,
      End: maxWidth,
    }
    if (!Object.hasOwn(next, event.key)) return
    event.preventDefault()
    commit(next[event.key as keyof typeof next])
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
      'aria-valuemin': minimumDetailsWidth,
      'aria-valuemax': maxWidth,
      'aria-valuenow': width,
      'aria-valuetext': width + ' pixels',
      onPointerDown,
      onPointerMove,
      onPointerUp,
      onLostPointerCapture,
      onKeyDown,
    },
  }
}
