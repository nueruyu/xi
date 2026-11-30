import { defaultRangeExtractor, useVirtualizer } from '@tanstack/react-virtual'
import { useCallback, useLayoutEffect, useRef, useState } from 'react'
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
  const followLatest = useRef(true)
  const [awayFromLatest, setAwayFromLatest] = useState(false)
  const [nearby, setNearby] = useState<ReadonlySet<MessageRef>>(new Set())
  const [scrollMargin, setScrollMargin] = useState(0)
  const [focusedRun, setFocusedRun] = useState<string>()
  const [focusEarlier, setFocusEarlier] = useState<string>()
  const { historyEnd, searchTarget, deferredBodyIds, visibleRuns, earlierCount } = history
  const [revealedSearch, setRevealedSearch] = useState<typeof searchTarget>(null)
  const searchSettled = !searchTarget || revealedSearch === searchTarget
  const pinned = [focusedRun, focusEarlier, searchTarget?.runId].map((id) =>
    visibleRuns.findIndex((run) => run.id === id),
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
    rangeExtractor: (range) =>
      Array.from(
        new Set([...defaultRangeExtractor(range), ...pinned.filter((index) => index >= 0)]),
      ).sort((a, b) => a - b),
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
    if (visible && hasRuns && followLatest.current) virtualizer.scrollToEnd()
  }, [visible, hasRuns, scrollMargin, history.oldestShown, historyEnd, virtualizer])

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

  useLayoutEffect(() => {
    const viewport = panel.current
    if (!visible || !viewport || !deferredBodyIds.length || !searchSettled) return
    const nodes = [
      ...viewport.querySelectorAll('[data-deferred-message], [data-deferred-instruction]'),
    ]
    const readId = (node: Element) =>
      node.getAttribute('data-deferred-instruction') ??
      Number(node.getAttribute('data-deferred-message'))
    if (typeof IntersectionObserver === 'undefined') {
      setNearby(new Set(nodes.map(readId)))
      return
    }
    let active = true
    const near = new Set<MessageRef>()
    const observer = new IntersectionObserver(
      (entries) => {
        if (!active) return
        for (const entry of entries) {
          const id = readId(entry.target)
          if (entry.isIntersecting) near.add(id)
          else near.delete(id)
        }
        setNearby(new Set(near))
      },
      { root: viewport, rootMargin: preloadMargin },
    )
    for (const node of nodes) observer.observe(node)
    return () => {
      active = false
      observer.disconnect()
    }
  }, [deferredBodyIds, visible, items, searchSettled])

  function pauseFollowing() {
    followLatest.current = false
    setAwayFromLatest(true)
  }
  function showEarlier(focusPrevious: boolean) {
    if (history.loadingEarlier || !history.firstVisible) return
    pauseFollowing()
    history.showEarlier(() => {
      if (focusPrevious) setFocusEarlier(history.previousRunId)
    })
  }
  function showMatch(match: Match) {
    pauseFollowing()
    history.showMatch(match)
  }
  function jumpToLatest() {
    history.showLatest()
    followLatest.current = true
    setAwayFromLatest(false)
    virtualizer.scrollToEnd()
  }
  function onScroll() {
    const viewport = panel.current
    if (!visible || !viewport) return
    followLatest.current =
      historyEnd === null &&
      viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < followLatestDistancePx
    setAwayFromLatest(!followLatest.current)
    if (!followLatest.current && earlierCount > 0) {
      if (
        viewport.scrollTop < loadEarlierDistancePx &&
        document.activeElement !== earlierButton.current &&
        !history.historyFailure
      )
        showEarlier(false)
      else history.pinWindow()
    }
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
    nearby: searchSettled ? nearby : noNearbyMessages,
    onScroll,
    awayFromLatest,
    showEarlier,
    showMatch,
    jumpToLatest,
  }
}
