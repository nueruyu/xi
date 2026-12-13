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

export function eventMembership(event: StoredEvent, previous: readonly StoredEvent[]) {
  const activity =
    event.kind === 'reasoning' ||
    event.kind.startsWith('tool_') ||
    event.kind === 'inference_started' ||
    event.kind === 'inference_finished'
  if (!activity && event.kind !== 'text') return {}
  const run = previous.filter((item) => item.runId === event.runId)
  const newestFirst = [...run].reverse()
  if (updates.has(event.kind) && event.toolCallId) {
    const call = newestFirst.find(
      (item) =>
        item.kind === 'tool_call' &&
        item.toolCallId === event.toolCallId &&
        item.text === event.text,
    )
    if (call) return { activityId: call.activityId, modelRequestId: call.modelRequestId }
  }

  const request = newestFirst.find((item) => item.kind === 'inference_started')
  const modelRequestId = event.kind === 'inference_started' ? event.id : request?.id
  if (event.kind === 'text') return { modelRequestId }
  if (event.kind === 'inference_finished') {
    return { activityId: request?.activityId, modelRequestId }
  }
  const lastBoundary = newestFirst.find((item) => boundaries.has(item.kind))
  const latestId = run.reduce(
    (id, item) => Math.max(id, item.activityId ?? firstActivityId),
    firstActivityId,
  )
  const first = run.find((item) => item.activityId === latestId)
  const activityId = first && lastBoundary && lastBoundary.id > first.id ? latestId + 1 : latestId
  return { activityId, modelRequestId }
}
