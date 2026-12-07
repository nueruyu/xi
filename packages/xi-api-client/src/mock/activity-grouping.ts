import type { StoredEvent } from './models.js'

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

  const lastBoundary = run.reduce((id, item) => (boundaries.has(item.kind) ? item.id : id), 0)
  const latestId = run.reduce((id, item) => Math.max(id, item.activityId ?? 0), 0)
  const first = run.find((item) => item.activityId === latestId)
  return first && first.id > lastBoundary ? latestId : latestId + 1
}
