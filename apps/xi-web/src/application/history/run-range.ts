import type { Run } from '@/domain/run'
import type { HistoryRecord, MessageRef } from '@/domain/history'
import { recentRunCount } from '@/application/read-models'

export interface RunRange {
  pinnedStartRunId: string | null
  endBeforeRunId: string | null
}

export function runRangeBounds(runs: readonly Run[], range: RunRange) {
  const start =
    range.pinnedStartRunId === null
      ? Math.max(0, runs.length - recentRunCount)
      : Math.max(
          0,
          runs.findIndex((run) => run.id === range.pinnedStartRunId),
        )
  const boundary = runs.findIndex((run) => run.id === range.endBeforeRunId)
  return { start, end: boundary < 0 ? runs.length : boundary }
}

export function deferredBodyIds(runsInRange: readonly Run[], events: readonly HistoryRecord[]) {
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
