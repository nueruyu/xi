import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import { type Activity, conversationActivity, reviewChanges } from '@/domain/history'
import type { Match } from './conversation-search'
import { recentRunWindowSize } from '@/application/ports'
import { firstVisibleRun, pageEnd, windowAroundMatch, deferredBodyIds } from './conversation-window'

export function useSessionConversation(runs: readonly Run[], events: readonly Activity[]) {
  const [oldestShown, setOldestShown] = useState<string | null>(null)
  const [historyEnd, setHistoryEnd] = useState<number | null>(null)
  const [searchTarget, setSearchTarget] = useState<{ id: string; query: string } | null>(null)
  const [openedTools, setOpenedTools] = useState<ReadonlyMap<number, readonly Activity[]>>(
    new Map(),
  )
  const activity = useMemo(() => conversationActivity(events, openedTools), [events, openedTools])
  const changes = useMemo(() => reviewChanges(events), [events])

  const firstVisible = firstVisibleRun(runs, oldestShown)
  const visibleRuns = useMemo(
    () => runs.slice(firstVisible, historyEnd ?? undefined),
    [runs, firstVisible, historyEnd],
  )
  const deferred = useMemo(() => deferredBodyIds(visibleRuns, events), [visibleRuns, events])

  function showEarlier() {
    if (firstVisible) setOldestShown(runs[Math.max(0, firstVisible - recentRunWindowSize)].id)
  }
  function showLater() {
    if (historyEnd !== null) setHistoryEnd(pageEnd(historyEnd, runs.length))
  }
  function showLatest() {
    setSearchTarget(null)
    setHistoryEnd(null)
    setOldestShown(null)
  }
  function showMatch(match: Match) {
    const { oldest, end } = windowAroundMatch(match.runIndex, runs)
    setOldestShown(oldest)
    setHistoryEnd(end)
    setSearchTarget({ id: match.target, query: match.query })
  }
  function pinWindow() {
    if (oldestShown === null && runs[firstVisible]) setOldestShown(runs[firstVisible].id)
  }
  function changeExpandedTools(markerId: number, steps?: readonly Activity[]) {
    setOpenedTools((previous) => {
      const next = new Map(previous)
      if (steps) next.set(markerId, steps)
      else next.delete(markerId)
      return next
    })
  }

  return {
    ...activity,
    changes,
    firstVisible,
    oldestShown,
    historyEnd,
    searchTarget,
    openedTools,
    visibleRuns,
    deferredBodyIds: deferred,
    lastEventId: events.at(-1)?.id,
    runCount: runs.length,
    earlierCount: Math.min(firstVisible, recentRunWindowSize),
    laterCount: historyEnd === null ? 0 : Math.min(recentRunWindowSize, runs.length - historyEnd),
    showEarlier,
    showLater,
    showLatest,
    showMatch,
    pinWindow,
    changeExpandedTools,
  }
}
