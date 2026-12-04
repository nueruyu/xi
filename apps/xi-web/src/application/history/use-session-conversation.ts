import { useMemo } from 'react'
import type { Run } from '@/domain/run'
import {
  type SessionHistory,
  type ToolHistorySummary,
  buildRunHistories,
  collectChanges,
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
  const runsInRange = useMemo(() => runs.slice(start, end), [runs, start, end])
  const historyByRun = useMemo(() => buildRunHistories(events), [events])
  const toolHistoryByRun = useMemo(
    () => new Map(toolHistorySummaries.map((summary) => [summary.runId, summary])),
    [toolHistorySummaries],
  )
  const changes = useMemo(() => collectChanges(events), [events])
  const deferred = useMemo(() => deferredBodyIds(runsInRange, events), [runsInRange, events])

  return {
    historyByRun,
    toolHistoryByRun,
    ...navigation,
    changes,
    runsInRange,
    deferredBodyIds: deferred,
    runCount: page?.totalRuns ?? runs.length,
  }
}
