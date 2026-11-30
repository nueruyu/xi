import { useLayoutEffect, useRef, useState } from 'react'
import type { Match, useSessionConversation } from '@/application/history'
import type { GenerationPreview } from '@/domain/run'
import type { MessageRef } from '@/domain/history'
import { revealMarkdownMatch } from 'coding-agent-ui'

const preloadMargin = '180px 0px'
const followLatestDistancePx = 64
const loadEarlierDistancePx = 32

export function useConversationViewport(
  history: ReturnType<typeof useSessionConversation>,
  visible: boolean,
  preview: GenerationPreview | null,
) {
  const panel = useRef<HTMLDivElement>(null)
  const earlierButton = useRef<HTMLButtonElement>(null)
  const followLatest = useRef(true)
  const anchor = useRef<{ article: HTMLElement; top: number; focusPrevious: boolean } | null>(null)
  const [awayFromLatest, setAwayFromLatest] = useState(false)
  const [nearby, setNearby] = useState<ReadonlySet<MessageRef>>(new Set())
  const { oldestShown, historyEnd, lastEventId, runCount, searchTarget, deferredBodyIds } = history

  useLayoutEffect(() => {
    if (visible && panel.current && followLatest.current)
      panel.current.scrollTop = panel.current.scrollHeight
  }, [visible, lastEventId, runCount, historyEnd, oldestShown, preview])

  useLayoutEffect(() => {
    const current = anchor.current
    const viewport = panel.current
    if (!current || !viewport) return
    anchor.current = null
    const previous = current.article.previousElementSibling
    if (current.focusPrevious && previous instanceof HTMLElement) {
      previous.focus({ preventScroll: true })
      viewport.scrollTop +=
        previous.getBoundingClientRect().top - viewport.getBoundingClientRect().top
    } else {
      viewport.scrollTop += current.article.getBoundingClientRect().top - current.top
    }
  }, [oldestShown])

  useLayoutEffect(() => {
    if (!searchTarget || !panel.current) return
    const message = document.getElementById(searchTarget.id)
    if (message) return revealMarkdownMatch(panel.current, message, searchTarget.query)
  }, [searchTarget])

  useLayoutEffect(() => {
    const viewport = panel.current
    if (!visible || !viewport || !deferredBodyIds.length) return
    if (typeof IntersectionObserver === 'undefined') {
      setNearby(new Set(deferredBodyIds))
      return
    }
    let active = true
    const near = new Set<MessageRef>()
    const observer = new IntersectionObserver(
      (entries) => {
        if (!active) return
        for (const entry of entries) {
          const id =
            entry.target.getAttribute('data-deferred-instruction') ??
            Number(entry.target.getAttribute('data-deferred-message'))
          if (entry.isIntersecting) near.add(id)
          else near.delete(id)
        }
        setNearby(new Set(near))
      },
      { root: viewport, rootMargin: preloadMargin },
    )
    for (const node of viewport.querySelectorAll(
      '[data-deferred-message], [data-deferred-instruction]',
    ))
      observer.observe(node)
    return () => {
      active = false
      observer.disconnect()
    }
  }, [deferredBodyIds, visible])

  function pauseFollowing() {
    followLatest.current = false
    setAwayFromLatest(true)
  }
  function showEarlier(focusPrevious: boolean) {
    const article = panel.current?.querySelector<HTMLElement>('article.run')
    if (!history.firstVisible || !article || anchor.current) return
    anchor.current = { article, top: article.getBoundingClientRect().top, focusPrevious }
    pauseFollowing()
    history.showEarlier()
  }
  function showMatch(match: Match) {
    anchor.current = null
    pauseFollowing()
    history.showMatch(match)
  }
  function jumpToLatest() {
    anchor.current = null
    history.showLatest()
    followLatest.current = true
    setAwayFromLatest(false)
    if (panel.current) panel.current.scrollTop = panel.current.scrollHeight
  }
  function onScroll() {
    const viewport = panel.current
    if (!visible || !viewport) return
    followLatest.current =
      historyEnd === null &&
      viewport.scrollHeight - viewport.scrollTop - viewport.clientHeight < followLatestDistancePx
    setAwayFromLatest(!followLatest.current)
    if (!followLatest.current && history.firstVisible > 0) {
      if (
        viewport.scrollTop < loadEarlierDistancePx &&
        document.activeElement !== earlierButton.current
      )
        showEarlier(false)
      else history.pinWindow()
    }
  }

  return {
    panel,
    earlierButton,
    nearby,
    onScroll,
    awayFromLatest,
    showEarlier,
    showMatch,
    jumpToLatest,
  }
}
