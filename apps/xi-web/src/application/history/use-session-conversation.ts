import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import {
  type Activity,
  type ToolHistorySummary,
  conversationActivity,
  reviewChanges,
} from '@/domain/history'
import { recentRunWindowSize } from '@/application/ports'
import { deferredBodyIds } from './conversation-window'
import { useConversationNavigation } from './use-conversation-navigation'

export function useSessionConversation(
  sessionId: string,
  runs: readonly Run[],
  events: readonly Activity[],
  toolHistorySummaries: readonly ToolHistorySummary[],
) {
  const {
    bounds: { start, end },
    ...navigation
  } = useConversationNavigation(sessionId, runs)
  const [expandedToolGroupsByRunId, setExpandedToolGroupsByRunId] = useState<
    ReadonlyMap<string, readonly Activity[]>
  >(new Map())

  const windowRuns = useMemo(() => runs.slice(start, end), [runs, start, end])
  const activity = useMemo(
    () => conversationActivity(events, toolHistorySummaries, expandedToolGroupsByRunId),
    [events, toolHistorySummaries, expandedToolGroupsByRunId],
  )
  const changes = useMemo(() => reviewChanges(events), [events])
  const deferred = useMemo(() => deferredBodyIds(windowRuns, events), [windowRuns, events])

  function changeExpandedTools(runId: string, steps?: readonly Activity[]) {
    setExpandedToolGroupsByRunId((previous) => {
      const next = new Map(previous)
      if (steps) next.set(runId, steps)
      else next.delete(runId)
      return next
    })
  }

  return {
    ...activity,
    ...navigation,
    changes,
    windowStartIndex: start,
    windowRuns,
    expandedToolGroupsByRunId,
    deferredBodyIds: deferred,
    runCount: runs.length,
    earlierCount: Math.min(start, recentRunWindowSize),
    laterCount: Math.min(recentRunWindowSize, runs.length - end),
    changeExpandedTools,
  }
}
