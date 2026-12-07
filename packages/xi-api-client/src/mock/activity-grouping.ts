import type { StoredEvent } from './models.js'

const firstActivityId = 1

// The simulator substitutes for the server and supplies the same Run-local Activity IDs.
const boundaries = new Set([
  'text',
  'completed',
  'follow_up_delivered',
  'approval_requested',
  'commit',
  'pushed',
  'pull_request',
  'stopping',
  'stopped',
  'cancelled',
  'failed',
  'interrupted',
])

const updates = new Set([
  'tool_started',
  'tool_progress',
  'tool_result',
  'tool_error',
  'tool_cancelled',
  'tool_interrupted',
])

export function activityId(event: StoredEvent, previous: readonly StoredEvent[]) {
  if (event.kind !== 'reasoning' && !event.kind.startsWith('tool_')) return undefined
  const run = previous.filter((item) => item.runId === event.runId)
  if (updates.has(event.kind) && event.toolCallId) {
    const newestFirst = [...run].reverse()
    const call = newestFirst.find(
      (item) =>
        item.kind === 'tool_call' &&
        item.toolCallId === event.toolCallId &&
        item.text === event.text,
    )
    if (call?.activityId !== undefined) return call.activityId
  }

  const lastBoundary = [...run].reverse().find((item) => boundaries.has(item.kind))
  const latestId = run.reduce(
    (id, item) => Math.max(id, item.activityId ?? firstActivityId),
    firstActivityId,
  )
  const first = run.find((item) => item.activityId === latestId)
  if (!first) return firstActivityId
  return lastBoundary && lastBoundary.id > first.id ? latestId + 1 : latestId
}
