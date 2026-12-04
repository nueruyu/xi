import {
  defaultRangeExtractor,
  useVirtualizer,
  type Range,
  type VirtualItem,
} from '@tanstack/react-virtual'
import { useCallback, useLayoutEffect, useRef, useState, type RefObject } from 'react'
import type { MessageMatch } from '@/application/conversation-search'
import type { useSessionConversation } from '@/application/history'
import type { MessageRef } from '@/domain/history'
import { revealMarkdownMatch } from 'coding-agent-ui'
import { historyMessageId } from './history-message-id'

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
  const jumpPending = useRef(false)
  const [awayFromLatest, setAwayFromLatest] = useState(false)
  const [scrollMargin, setScrollMargin] = useState(0)
  const [focusedRun, setFocusedRun] = useState<string>()
  const {
    pinnedStartRunId,
    rangeIncludesLatest,
    searchFocusTarget,
    prependedRunFocus,
    deferredBodyIds,
    runsInRange,
    earlierCount,
  } = history
  const [revealedSearch, setRevealedSearch] = useState<typeof searchFocusTarget>(null)
  const searchSettled = !searchFocusTarget || revealedSearch === searchFocusTarget
  const [revealedRunFocus, setRevealedRunFocus] = useState<typeof prependedRunFocus>(null)
  const pendingRunFocus = prependedRunFocus === revealedRunFocus ? null : prependedRunFocus
  const focusedIndex = runsInRange.findIndex((run) => run.id === focusedRun)
  const earlierIndex = runsInRange.findIndex((run) => run.id === pendingRunFocus?.runId)
  const matchIndex = runsInRange.findIndex((run) => run.id === searchFocusTarget?.target.runId)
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
    count: runsInRange.length,
    getScrollElement: () => panel.current,
    getItemKey: useCallback((index: number) => runsInRange[index].id, [runsInRange]),
    estimateSize: () => estimatedRunHeightPx,
    gap: runGapPx,
    overscan: 4,
    scrollMargin,
    scrollEndThreshold: followLatestDistancePx,
    anchorTo: 'end',
    followOnAppend: !awayFromLatest,
    rangeExtractor: mountedRunIndexes,
  })
  const virtualRows = virtualizer.getVirtualItems()
  const hasRuns = runsInRange.length > 0
  const searchLocation = searchFocusTarget?.target
  const searchReady =
    searchLocation !== undefined &&
    (searchLocation.kind === 'prompt' ||
      history.historyByRun
        .get(searchLocation.runId)
        ?.some((event) => event.id === searchLocation.eventId))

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
    if (
      visible &&
      hasRuns &&
      rangeIncludesLatest &&
      (followingLatest.current || jumpPending.current)
    ) {
      jumpPending.current = false
      followingLatest.current = true
      setAwayFromLatest(false)
      virtualizer.scrollToEnd()
    }
  }, [visible, hasRuns, scrollMargin, pinnedStartRunId, rangeIncludesLatest, virtualizer])

  useLayoutEffect(() => {
    if (!visible || !pendingRunFocus || !panel.current) return
    const article = [...panel.current.querySelectorAll<HTMLElement>('article[data-run-id]')].find(
      (node) => node.dataset.runId === pendingRunFocus.runId,
    )
    if (!article) return
    article.focus({ preventScroll: true })
    article.scrollIntoView({ block: 'start' })
    setRevealedRunFocus(pendingRunFocus)
  }, [visible, pendingRunFocus, virtualRows])

  useLayoutEffect(() => {
    const viewport = panel.current
    if (!visible || !searchFocusTarget || !searchReady || !viewport) return
    let clear: (() => void) | undefined
    // Reveal the text after measurements and the virtual scroll anchor settle.
    let frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
        const message = document.getElementById(historyMessageId(searchFocusTarget.target))
        if (!message) return
        message.focus({ preventScroll: true })
        clear = revealMarkdownMatch(viewport, message, searchFocusTarget.query)
        setRevealedSearch(searchFocusTarget)
      })
    })
    return () => {
      cancelAnimationFrame(frame)
      clear?.()
    }
  }, [visible, searchFocusTarget, searchReady, scrollMargin])

  // Do not fetch messages near the old scroll position while revealing a match.
  const nearby = useNearbyMessages(panel, visible && searchSettled, virtualRows, deferredBodyIds)

  function followLatest(follow: boolean) {
    followingLatest.current = follow
    setAwayFromLatest(!follow)
  }
  function showEarlier(focusPrevious: boolean) {
    if (history.loadingHistory || earlierCount === 0) return
    jumpPending.current = false
    followLatest(false)
    history.showEarlier(focusPrevious)
  }
  function showMatch(match: MessageMatch) {
    jumpPending.current = false
    followLatest(false)
    history.showMatch(match)
  }
  function jumpToLatest() {
    jumpPending.current = !rangeIncludesLatest
    history.showLatest()
    followLatest(true)
    if (rangeIncludesLatest) virtualizer.scrollToEnd()
  }
  function onScroll() {
    const viewport = panel.current
    if (!visible || !viewport || (jumpPending.current && !history.historyFailure)) return
    const distanceFromEnd = viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight
    const atLatest = rangeIncludesLatest && distanceFromEnd < followLatestDistancePx
    followLatest(atLatest)
    if (atLatest || earlierCount === 0) return

    const atStart = viewport.scrollTop < loadEarlierDistancePx
    const loadButtonFocused = document.activeElement === earlierButton.current
    if (atStart && !loadButtonFocused && !history.historyFailure) showEarlier(false)
    else history.pinRunRange()
  }

  return {
    panel,
    list,
    earlierButton,
    virtualRows,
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
