import { useCallback, useMemo, useRef, useState } from 'react'

export function usePaneLayout(initiallyOpen = false) {
  const [open, setOpen] = useState(initiallyOpen)
  const [expanded, setExpanded] = useState(false)
  const [canSplit, setCanSplit] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  const closeButton = useRef<HTMLButtonElement>(null)
  const origin = useRef<HTMLElement | null>(null)

  const focusClose = useCallback(() => {
    const source = document.activeElement
    requestAnimationFrame(() => {
      if (document.activeElement === source || document.activeElement === document.body)
        closeButton.current?.focus({ preventScroll: true })
    })
  }, [])

  const show = useCallback(() => {
    origin.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    setOpen(true)
    focusClose()
  }, [focusClose])

  const hide = useCallback((restoreFocus = true) => {
    const source = document.activeElement
    setOpen(false)
    setExpanded(false)
    if (restoreFocus)
      requestAnimationFrame(() => {
        if (document.activeElement !== source && document.activeElement !== document.body) return
        const target = origin.current?.isConnected ? origin.current : trigger.current
        target?.focus({ preventScroll: true })
      })
  }, [])

  const toggleExpanded = useCallback(() => setExpanded((value) => !value), [])
  return useMemo(
    () => ({
      open,
      expanded,
      canSplit,
      setCanSplit,
      focusClose,
      show,
      hide,
      trigger,
      closeButton,
      coversPrimary: open && (expanded || !canSplit),
      toggleExpanded,
    }),
    [open, expanded, canSplit, focusClose, show, hide, toggleExpanded],
  )
}
