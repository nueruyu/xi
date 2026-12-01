import type { Run } from '@/domain/run'
import type { Activity, MessageRef } from '@/domain/history'
import { recentRunWindowSize } from '@/application/ports'

const contextRunsBeforeMatch = 3

export function firstVisibleRun(runs: readonly Run[], pinnedStartRunId: string | null) {
  if (pinnedStartRunId === null) return Math.max(0, runs.length - recentRunWindowSize)
  return Math.max(
    0,
    runs.findIndex((run) => run.id === pinnedStartRunId),
  )
}

export function pageEnd(start: number, runCount: number) {
  const end = start + recentRunWindowSize
  return end < runCount ? end : null
}

export function windowAroundMatch(index: number, runCount: number) {
  const start = Math.max(0, index - contextRunsBeforeMatch)
  return { start, end: pageEnd(start, runCount) }
}

export function deferredBodyIds(visibleRuns: readonly Run[], events: readonly Activity[]) {
  const visible = new Set(visibleRuns.map((run) => run.id))
  const refs: MessageRef[] = events
    .filter((event) => event.textDeferred && visible.has(event.runId))
    .map((event) => event.id)
  for (const run of visibleRuns) {
    if (run.promptRef) refs.push(run.promptRef)
    for (const input of run.followUps) if (input.promptRef) refs.push(input.promptRef)
  }
  return refs
}
