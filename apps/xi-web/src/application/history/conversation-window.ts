import type { Run } from '@/domain/run'
import type { Activity, MessageRef } from '@/domain/history'
import { recentRunWindowSize } from '@/application/ports'

export interface ConversationWindow {
  pinnedStartRunId: string | null
  endBeforeRunId: string | null
}

export function conversationWindowBounds(runs: readonly Run[], window: ConversationWindow) {
  const start =
    window.pinnedStartRunId === null
      ? Math.max(0, runs.length - recentRunWindowSize)
      : Math.max(
          0,
          runs.findIndex((run) => run.id === window.pinnedStartRunId),
        )
  const boundary = runs.findIndex((run) => run.id === window.endBeforeRunId)
  return { start, end: boundary < 0 ? runs.length : boundary }
}

export function deferredBodyIds(windowRuns: readonly Run[], events: readonly Activity[]) {
  const visible = new Set(windowRuns.map((run) => run.id))
  const refs: MessageRef[] = events
    .filter((event) => event.textDeferred && visible.has(event.runId))
    .map((event) => event.id)
  for (const run of windowRuns) {
    if (run.promptRef) refs.push(run.promptRef)
    for (const input of run.followUps) if (input.promptRef) refs.push(input.promptRef)
  }
  return refs
}
