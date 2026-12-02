import { useEffect, useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import {
  type HistoryRecord,
  type SessionHistory,
  type ToolHistorySummary,
  buildConversationHistory,
  reviewChanges,
} from '@/domain/history'
import type { ConversationPageInfo } from '@/application/read-models'
import { deferredBodyIds } from './run-range'
import { useConversationNavigation } from './use-conversation-navigation'

export function useSessionConversation(
  sessionId: string,
  runs: readonly Run[],
  events: SessionHistory,
  toolHistorySummaries: readonly ToolHistorySummary[],
  page?: ConversationPageInfo,
) {
  const {
    bounds: { start, end },
    ...navigation
  } = useConversationNavigation(sessionId, runs, page)
  const [expandedToolGroupsByRunId, setExpandedToolGroupsByRunId] = useState<
    ReadonlyMap<string, readonly HistoryRecord[]>
  >(new Map())

  useEffect(() => {
    if (!page) return
    const retained = new Set(runs.map((run) => run.id))
    setExpandedToolGroupsByRunId((groups) => {
      if ([...groups.keys()].every((id) => retained.has(id))) return groups
      return new Map([...groups].filter(([id]) => retained.has(id)))
    })
  }, [page, runs])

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
    runsInRange,
    expandedToolGroupsByRunId,
    deferredBodyIds: deferred,
    runCount: page?.totalRuns ?? runs.length,
    changeExpandedTools,
  }
}
