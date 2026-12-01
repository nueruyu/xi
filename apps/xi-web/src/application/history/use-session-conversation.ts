import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import {
  type HistoryRecord,
  type SessionHistory,
  type ToolHistorySummary,
  buildConversationHistory,
  reviewChanges,
} from '@/domain/history'
import { recentRunCount } from '@/application/read-models'
import { deferredBodyIds } from './run-range'
import { useConversationNavigation } from './use-conversation-navigation'

export function useSessionConversation(
  sessionId: string,
  runs: readonly Run[],
  events: SessionHistory,
  toolHistorySummaries: readonly ToolHistorySummary[],
) {
  const {
    bounds: { start, end },
    ...navigation
  } = useConversationNavigation(sessionId, runs)
  const [expandedToolGroupsByRunId, setExpandedToolGroupsByRunId] = useState<
    ReadonlyMap<string, readonly HistoryRecord[]>
  >(new Map())

  const runsInRange = useMemo(() => runs.slice(start, end), [runs, start, end])
  const history = useMemo(
    () => buildConversationHistory(events, toolHistorySummaries, expandedToolGroupsByRunId),
    [events, toolHistorySummaries, expandedToolGroupsByRunId],
  )
  const changes = useMemo(() => reviewChanges(events), [events])
  const deferred = useMemo(() => deferredBodyIds(runsInRange, events), [runsInRange, events])

  function changeExpandedTools(runId: string, steps?: readonly HistoryRecord[]) {
    setExpandedToolGroupsByRunId((previous) => {
      const next = new Map(previous)
      if (steps) next.set(runId, steps)
      else next.delete(runId)
      return next
    })
  }

  return {
    ...history,
    ...navigation,
    changes,
    rangeStartIndex: start,
    runsInRange,
    expandedToolGroupsByRunId,
    deferredBodyIds: deferred,
    runCount: runs.length,
    earlierCount: Math.min(start, recentRunCount),
    laterCount: Math.min(recentRunCount, runs.length - end),
    changeExpandedTools,
  }
}
