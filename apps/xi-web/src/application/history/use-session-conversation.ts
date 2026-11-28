import { useMemo, useState } from 'react'
import type { Activity, MessageRef, Run } from '@/domain/run'
import { activityByRun, reviewChanges } from './activity'
import type { Match } from './conversation-search'

const historyPageSize = 50

export function useSessionConversation(runs: readonly Run[], events: readonly Activity[]) {
  const [oldestShown, setOldestShown] = useState<string | null>(null)
  const [historyEnd, setHistoryEnd] = useState<number | null>(null)
  const [searchTarget, setSearchTarget] = useState<{ id: string; query: string } | null>(null)
  const [openedTools, setOpenedTools] = useState<ReadonlyMap<number, readonly Activity[]>>(
    new Map(),
  )
  const activity = useMemo(() => {
    const markers = new Map<string, Activity>()
    const transcript: Activity[] = []
    for (const event of events) {
      if (event.kind === 'tool_history') {
        markers.set(event.runId, event)
        for (const step of openedTools.get(event.id) ?? []) transcript.push(step)
      } else transcript.push(event)
    }
    if (openedTools.size) transcript.sort((a, b) => a.id - b.id)
    return { byRun: activityByRun(transcript), markers }
  }, [events, openedTools])
  const changes = useMemo(() => reviewChanges(events), [events])

  const firstVisible =
    oldestShown === null
      ? Math.max(0, runs.length - historyPageSize)
      : Math.max(
          0,
          runs.findIndex((run) => run.id === oldestShown),
        )
  const visibleRuns = useMemo(
    () => runs.slice(firstVisible, historyEnd ?? undefined),
    [runs, firstVisible, historyEnd],
  )
  const deferredBodyIds = useMemo(() => {
    const visible = new Set(visibleRuns.map((run) => run.id))
    const refs: MessageRef[] = events
      .filter((event) => event.textDeferred && visible.has(event.runId))
      .map((event) => event.id)
    for (const run of visibleRuns) {
      if (run.promptRef) refs.push(run.promptRef)
      for (const input of run.followUps) if (input.promptRef) refs.push(input.promptRef)
    }
    return refs
  }, [visibleRuns, events])

  function showEarlier() {
    if (firstVisible) setOldestShown(runs[Math.max(0, firstVisible - historyPageSize)].id)
  }
  function showLater() {
    if (historyEnd !== null)
      setHistoryEnd(
        historyEnd + historyPageSize < runs.length ? historyEnd + historyPageSize : null,
      )
  }
  function showLatest() {
    setSearchTarget(null)
    setHistoryEnd(null)
    setOldestShown(null)
  }
  function showMatch(match: Match) {
    const start = Math.max(0, match.runIndex - 3)
    setOldestShown(runs[start].id)
    setHistoryEnd(start + historyPageSize < runs.length ? start + historyPageSize : null)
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
    deferredBodyIds,
    lastEventId: events.at(-1)?.id,
    runCount: runs.length,
    earlierCount: Math.min(firstVisible, historyPageSize),
    laterCount: historyEnd === null ? 0 : Math.min(historyPageSize, runs.length - historyEnd),
    showEarlier,
    showLater,
    showLatest,
    showMatch,
    pinWindow,
    changeExpandedTools,
  }
}
