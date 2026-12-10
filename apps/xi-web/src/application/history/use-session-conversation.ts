import { useMemo } from 'react'
import type { Run } from '@/domain/run'
import {
  type SessionHistory,
  type MessageRef,
  type ToolHistorySummary,
  buildRunHistories,
  collectChanges,
} from '@/domain/history'
import type { ConversationPageInfo } from '@/application/read-models'
import { useConversationNavigation } from './use-conversation-navigation'

export function useSessionConversation(
  sessionId: string,
  runs: readonly Run[],
  events: SessionHistory,
  toolHistorySummaries: readonly ToolHistorySummary[],
  page?: ConversationPageInfo,
) {
  const navigation = useConversationNavigation(sessionId, runs, page)
  const historyByRun = useMemo(() => buildRunHistories(events), [events])
  const toolHistoryByRun = useMemo(
    () => new Map(toolHistorySummaries.map((summary) => [summary.runId, summary])),
    [toolHistorySummaries],
  )
  const changes = useMemo(() => collectChanges(events), [events])
  const deferred = useMemo(() => deferredBodyIds(runs, events), [runs, events])

  return {
    historyByRun,
    toolHistoryByRun,
    ...navigation,
    changes,
    runsInRange: runs,
    deferredBodyIds: deferred,
    runCount: page?.totalRuns ?? runs.length,
  }
}

function deferredBodyIds(runsInRange: readonly Run[], events: SessionHistory) {
  const visible = new Set(runsInRange.map((run) => run.id))
  const refs: MessageRef[] = events
    .filter((event) => event.textDeferred && visible.has(event.runId))
    .map((event) => event.id)
  for (const run of runsInRange) {
    if (run.promptRef) refs.push(run.promptRef)
    for (const input of run.followUps) if (input.promptRef) refs.push(input.promptRef)
  }
  return refs
}
