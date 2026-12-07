import type { StoredEvent } from './models.js'

// The simulator substitutes for the server and supplies the same boundary IDs.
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

export function activityAfterEventId(event: StoredEvent, previous: readonly StoredEvent[]) {
  if (boundaries.has(event.kind)) return event.id
  if (event.kind !== 'reasoning' && !event.kind.startsWith('tool_')) return undefined
  if (updates.has(event.kind) && event.toolCallId) {
    const call = previous.find(
      (item) =>
        item.runId === event.runId &&
        item.kind === 'tool_call' &&
        item.toolCallId === event.toolCallId &&
        item.text === event.text,
    )
    if (call) return call.activityAfterEventId ?? 0
  }
  for (let i = previous.length - 1; i >= 0; i--) {
    const item = previous[i]
    if (item.runId === event.runId && boundaries.has(item.kind)) return item.id
  }
  return 0
}
