import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import { type Activity, conversationActivity, reviewChanges } from '@/domain/history'
import type { Match } from './conversation-search'
import { recentRunWindowSize } from '@/application/ports'
import { firstVisibleRun, pageEnd, windowAroundMatch, deferredBodyIds } from './conversation-window'
import { useRunActivity } from './use-run-activity'

export function useSessionConversation(
  id: string,
  runs: readonly Run[],
  events: readonly Activity[],
) {
  const archive = useRunActivity(id)
  const [oldestShown, setOldestShown] = useState<string | null>(null)
  const [historyEnd, setHistoryEnd] = useState<number | null>(null)
  const [searchTarget, setSearchTarget] = useState<{
    id: string
    runId: string
    query: string
  } | null>(null)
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

  function showEarlier(beforeReveal?: () => void) {
    if (!firstVisible) return
    const earlier = runs.slice(Math.max(0, firstVisible - recentRunWindowSize), firstVisible)
    void archive.open(earlier, () => {
      beforeReveal?.()
      setOldestShown(earlier[0].id)
    })
  }
  function showLater() {
    if (historyEnd === null) return
    const end = pageEnd(historyEnd, runs.length)
    void archive.open(runs.slice(historyEnd, end ?? undefined), () => setHistoryEnd(end))
  }
  function showLatest() {
    archive.cancel()
    setSearchTarget(null)
    setHistoryEnd(null)
    setOldestShown(null)
  }
  function showMatch(match: Match) {
    const run = runs[match.runIndex]
    if (!run) return
    const { oldest, end } = windowAroundMatch(match.runIndex, runs)
    const start = runs.findIndex((item) => item.id === oldest)
    void archive.open(
      runs.slice(start, end ?? undefined),
      () => {
        setOldestShown(oldest)
        setHistoryEnd(end)
        setSearchTarget({ id: match.target, runId: run.id, query: match.query })
      },
      true,
    )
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
    runCount: runs.length,
    earlierCount: Math.min(firstVisible, recentRunWindowSize),
    laterCount: historyEnd === null ? 0 : Math.min(recentRunWindowSize, runs.length - historyEnd),
    previousRunId: runs[firstVisible - 1]?.id,
    loadingEarlier: archive.loading,
    historyFailure: archive.failure,
    showEarlier,
    showLater,
    showLatest,
    showMatch,
    pinWindow,
    changeExpandedTools,
  }
}
