import { useCallback, useRef, useState } from 'react'

const minimumSplitWidth = 800

export function useChangesPane() {
  const [open, setOpen] = useState(false)
  const [expanded, setExpanded] = useState(false)
  const [canSplit, setCanSplit] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const origin = useRef<HTMLElement | null>(null)
  const measure = useCallback((node: HTMLDivElement | null) => {
    if (!node) return
    const resize = () => setCanSplit(node.clientWidth >= minimumSplitWidth)
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  function show() {
    origin.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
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
  return {
    open,
    expanded,
    canSplit,
    measure,
    show,
    hide,
    trigger,
    closeButton,
    coversConversation: open && (expanded || !canSplit),
    toggleExpanded: () => setExpanded((value) => !value),
  }
}
