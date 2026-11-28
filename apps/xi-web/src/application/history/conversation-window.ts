import type { Run } from '@/domain/run'
import type { Activity, MessageRef } from '@/domain/history'
import { recentRunWindowSize } from '@/application/ports'

const contextRunsBeforeMatch = 3

export function firstVisibleRun(runs: readonly Run[], oldestShown: string | null) {
  return oldestShown === null
    ? Math.max(0, runs.length - recentRunWindowSize)
    : Math.max(
        0,
        runs.findIndex((run) => run.id === oldestShown),
      )
}

export function pageEnd(start: number, runCount: number) {
  const end = start + recentRunWindowSize
  return end < runCount ? end : null
}

export function windowAroundMatch(index: number, runs: readonly Run[]) {
  const start = Math.max(0, index - contextRunsBeforeMatch)
  return { oldest: runs[start].id, end: pageEnd(start, runs.length) }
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
