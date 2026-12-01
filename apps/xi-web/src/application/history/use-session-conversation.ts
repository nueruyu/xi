import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import { type Activity, conversationActivity, reviewChanges } from '@/domain/history'
import { recentRunWindowSize } from '@/application/ports'
import type { Match } from './conversation-search'
import { firstVisibleRun, pageEnd, windowAroundMatch, deferredBodyIds } from './conversation-window'
import { useRunActivity } from './use-run-activity'

interface ConversationWindow {
  pinnedStartRunId: string | null
  endIndex: number | null
  searchTarget: { id: string; runId: string; query: string } | null
}

const latestWindow: ConversationWindow = {
  pinnedStartRunId: null,
  endIndex: null,
  searchTarget: null,
}

export function useSessionConversation(
  sessionId: string,
  runs: readonly Run[],
  events: readonly Activity[],
) {
  const archive = useRunActivity(sessionId)
  const [window, setWindow] = useState(latestWindow)
  const [openedTools, setOpenedTools] = useState<ReadonlyMap<number, readonly Activity[]>>(
    new Map(),
  )

  const { pinnedStartRunId, endIndex, searchTarget } = window
  const firstVisible = firstVisibleRun(runs, pinnedStartRunId)
  const visibleRuns = useMemo(
    () => runs.slice(firstVisible, endIndex ?? undefined),
    [runs, firstVisible, endIndex],
  )
  const activity = useMemo(() => conversationActivity(events, openedTools), [events, openedTools])
  const changes = useMemo(() => reviewChanges(events), [events])
  const deferred = useMemo(() => deferredBodyIds(visibleRuns, events), [visibleRuns, events])

  function showEarlier(onReveal?: (previousRunId: string) => void) {
    if (firstVisible === 0) return
    const startIndex = Math.max(0, firstVisible - recentRunWindowSize)
    const earlierRuns = runs.slice(startIndex, firstVisible)
    const previousRunId = runs[firstVisible - 1].id

    archive.openPage({
      runIds: earlierRuns.map((run) => run.id),
      reveal: () => {
        setWindow((current) => ({ ...current, pinnedStartRunId: earlierRuns[0].id }))
        onReveal?.(previousRunId)
      },
    })
  }

  function showLater() {
    if (endIndex === null) return
    const nextEndIndex = pageEnd(endIndex, runs.length)
    const laterRuns = runs.slice(endIndex, nextEndIndex ?? undefined)
    archive.openPage({
      runIds: laterRuns.map((run) => run.id),
      reveal: () => setWindow((current) => ({ ...current, endIndex: nextEndIndex })),
    })
  }

  function showMatch(match: Match) {
    const run = runs[match.runIndex]
    if (!run) return
    const { start, end } = windowAroundMatch(match.runIndex, runs.length)
    const contextRuns = runs.slice(start, end ?? undefined)

    archive.openSearchResult({
      runIds: contextRuns.map((run) => run.id),
      reveal: () =>
        setWindow({
          pinnedStartRunId: contextRuns[0].id,
          endIndex: end,
          searchTarget: { id: match.target, runId: run.id, query: match.query },
        }),
    })
  }

  function showLatest() {
    archive.cancelNavigation()
    setWindow(latestWindow)
  }

  function pinWindow() {
    const firstRun = runs[firstVisible]
    if (!firstRun || pinnedStartRunId !== null) return
    setWindow((current) => ({ ...current, pinnedStartRunId: firstRun.id }))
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
    pinnedStartRunId,
    windowIncludesLatest: endIndex === null,
    searchTarget,
    openedTools,
    visibleRuns,
    deferredBodyIds: deferred,
    runCount: runs.length,
    earlierCount: Math.min(firstVisible, recentRunWindowSize),
    laterCount: endIndex === null ? 0 : Math.min(recentRunWindowSize, runs.length - endIndex),
    loadingHistory: archive.loading,
    historyFailure: archive.failure,
    showEarlier,
    showLater,
    showLatest,
    showMatch,
    pinWindow,
    changeExpandedTools,
  }
}
