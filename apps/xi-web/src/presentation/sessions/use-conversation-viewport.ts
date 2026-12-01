import {
  defaultRangeExtractor,
  useVirtualizer,
  type Range,
  type VirtualItem,
} from '@tanstack/react-virtual'
import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import { messageTarget, type Match, type useSessionConversation } from '@/application/history'
import type { MessageRef } from '@/domain/history'
import { revealMarkdownMatch } from 'coding-agent-ui'

const preloadMargin = '180px 0px'
const followLatestDistancePx = 64
const loadEarlierDistancePx = 32
const estimatedRunHeightPx = 220
const runGapPx = 15
const noNearbyMessages: ReadonlySet<MessageRef> = new Set()

export function useConversationViewport(
  history: ReturnType<typeof useSessionConversation>,
  visible: boolean,
) {
  const panel = useRef<HTMLDivElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const earlierButton = useRef<HTMLButtonElement>(null)
  const followingLatest = useRef(true)
  const [awayFromLatest, setAwayFromLatest] = useState(false)
  const [scrollMargin, setScrollMargin] = useState(0)
  const [focusedRun, setFocusedRun] = useState<string>()
  const [focusEarlier, setFocusEarlier] = useState<string>()
  const {
    pinnedStartRunId,
    windowIncludesLatest,
    searchTarget,
    deferredBodyIds,
    visibleRuns,
    earlierCount,
  } = history
  const [revealedSearch, setRevealedSearch] = useState<typeof searchTarget>(null)
  const searchSettled = !searchTarget || revealedSearch === searchTarget
  const focusedIndex = visibleRuns.findIndex((run) => run.id === focusedRun)
  const earlierIndex = visibleRuns.findIndex((run) => run.id === focusEarlier)
  const matchIndex = visibleRuns.findIndex((run) => run.id === searchTarget?.runId)
  const mountedRunIndexes = useCallback(
    (range: Range) => {
      const indexes = new Set(defaultRangeExtractor(range))
      // Keep focus and navigation targets mounted even when outside the viewport.
      for (const index of [focusedIndex, earlierIndex, matchIndex])
        if (index >= 0) indexes.add(index)
      return [...indexes].sort((a, b) => a - b)
    },
    [focusedIndex, earlierIndex, matchIndex],
  )
  const virtualizer = useVirtualizer({
    count: visibleRuns.length,
    getScrollElement: () => (visible ? panel.current : null),
    getItemKey: useCallback((index: number) => visibleRuns[index].id, [visibleRuns]),
    estimateSize: () => estimatedRunHeightPx,
    gap: runGapPx,
    overscan: 4,
    scrollMargin,
    scrollEndThreshold: followLatestDistancePx,
    anchorTo: 'end',
    followOnAppend: !awayFromLatest,
    rangeExtractor: mountedRunIndexes,
  })
  const items = virtualizer.getVirtualItems()
  const hasRuns = visibleRuns.length > 0
  const searchReady =
    searchTarget &&
    (searchTarget.id === messageTarget.prompt(searchTarget.runId) ||
      history.byRun
        .get(searchTarget.runId)
        ?.some((event) => messageTarget.event(event.id) === searchTarget.id))

  useLayoutEffect(() => {
    if (!visible || !list.current) return
    function updateMargin() {
      if (list.current) setScrollMargin(list.current.offsetTop)
    }
    updateMargin()
    const observer = new ResizeObserver(updateMargin)
    if (panel.current) observer.observe(panel.current)
    if (earlierButton.current) observer.observe(earlierButton.current)
    return () => observer.disconnect()
  }, [visible, hasRuns, earlierCount])

  useLayoutEffect(() => {
    if (visible && hasRuns && followingLatest.current) virtualizer.scrollToEnd()
  }, [visible, hasRuns, scrollMargin, pinnedStartRunId, windowIncludesLatest, virtualizer])

  useLayoutEffect(() => {
    if (!visible || !focusEarlier || !panel.current) return
    const article = [...panel.current.querySelectorAll<HTMLElement>('article[data-run-id]')].find(
      (node) => node.dataset.runId === focusEarlier,
    )
    if (!article) return
    article.focus({ preventScroll: true })
    article.scrollIntoView({ block: 'start' })
    setFocusEarlier(undefined)
  }, [visible, focusEarlier, items])

  useLayoutEffect(() => {
    const viewport = panel.current
    if (!visible || !searchTarget || !searchReady || !viewport) return
    let clear: (() => void) | undefined
    // Reveal the text after measurements and the virtual scroll anchor settle.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
        const message = document.getElementById(searchTarget.id)
        if (!message) return
        message.focus({ preventScroll: true })
        clear = revealMarkdownMatch(viewport, message, searchTarget.query)
        setRevealedSearch(searchTarget)
      })
    })
    return () => {
      cancelAnimationFrame(frame)
      clear?.()
    }
  }, [visible, searchTarget, searchReady, scrollMargin])

  // Do not fetch messages near the old scroll position while revealing a match.
  const nearby = useNearbyMessages(panel, visible && searchSettled, items, deferredBodyIds)

  function followLatest(follow: boolean) {
    followingLatest.current = follow
    setAwayFromLatest(!follow)
  }
  function showEarlier(focusPrevious: boolean) {
    if (history.loadingHistory || earlierCount === 0) return
    followLatest(false)
    history.showEarlier(focusPrevious ? setFocusEarlier : undefined)
  }
  function showMatch(match: Match) {
    followLatest(false)
    history.showMatch(match)
  }
  function jumpToLatest() {
    history.showLatest()
    followLatest(true)
    virtualizer.scrollToEnd()
  }
  function onScroll() {
    const viewport = panel.current
    if (!visible || !viewport) return
    const distanceFromEnd = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight
    const atLatest = windowIncludesLatest && distanceFromEnd < followLatestDistancePx
    followLatest(atLatest)
    if (atLatest || earlierCount === 0) return

    const atStart = viewport.scrollTop < loadEarlierDistancePx
    const loadButtonFocused = document.activeElement === earlierButton.current
    if (atStart && !loadButtonFocused && !history.historyFailure) showEarlier(false)
    else history.pinWindow()
  }

  return {
    panel,
    list,
    earlierButton,
    items,
    scrollMargin,
    measureRun: virtualizer.measureElement,
    listHeight: virtualizer.getTotalSize(),
    setFocusedRun,
    nearby,
    onScroll,
    awayFromLatest,
    showEarlier,
    showMatch,
    jumpToLatest,
  }
}

function useNearbyMessages(
  panel: RefObject<HTMLDivElement | null>,
  enabled: boolean,
  mountedRows: readonly VirtualItem[],
  deferredIds: readonly MessageRef[],
) {
  const [nearby, setNearby] = useState(noNearbyMessages)
  useLayoutEffect(() => {
    const viewport = panel.current
    if (!enabled || !viewport || !deferredIds.length) return
    const nodes = viewport.querySelectorAll('[data-deferred-message], [data-deferred-instruction]')
    const readId = (node: Element) =>
      node.getAttribute('data-deferred-instruction') ??
      Number(node.getAttribute('data-deferred-message'))
    if (typeof IntersectionObserver === 'undefined') {
      setNearby(new Set(Array.from(nodes, readId)))
      return
    }

    const intersecting = new Set<MessageRef>()
    let active = true
    const observer = new IntersectionObserver(
      (entries) => {
        if (!active) return
        for (const entry of entries) {
          const id = readId(entry.target)
          if (entry.isIntersecting) intersecting.add(id)
          else intersecting.delete(id)
        }
        setNearby(new Set(intersecting))
      },
      { root: viewport, rootMargin: preloadMargin },
    )
    for (const node of nodes) observer.observe(node)
    return () => {
      active = false
      observer.disconnect()
    }
  }, [panel, enabled, mountedRows, deferredIds])
  return enabled ? nearby : noNearbyMessages
}
