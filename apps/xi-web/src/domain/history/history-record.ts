import type { HistoryRecord, ToolHistorySummary, ToolExecutionState, ToolOutcome } from './models'

// Older servers and browser snapshots encode the outcome only in the event kind.
const legacyOutcomes = new Map<string, ToolOutcome>([
  ['tool_result', 'completed'],
  ['tool_error', 'failed'],
  ['tool_cancelled', 'cancelled'],
  ['tool_interrupted', 'interrupted'],
])

export function toolOutcome(event: HistoryRecord): ToolOutcome | undefined {
  const state: ToolExecutionState | undefined = event.toolState
  if (state === undefined) return legacyOutcomes.get(event.kind)
  return state === 'queued' || state === 'running' ? undefined : state
}

export function toolUpdateField(event: HistoryRecord) {
  if (event.kind === 'tool_progress') return 'progress'
  if (event.toolState === 'running' || event.kind === 'tool_started') return 'started'
  if (toolOutcome(event)) return 'result'
}

export function appendHistoryRecord(
  events: readonly HistoryRecord[],
  event: HistoryRecord,
): readonly HistoryRecord[] {
  const field = toolUpdateField(event)
  if (event.toolCallId && (field === 'progress' || field === 'result')) {
    const isSameCall = (entry: HistoryRecord) =>
      entry.toolCallId === event.toolCallId && entry.runId === event.runId
    const preview = events.find((entry) => entry.kind === 'tool_progress' && isSameCall(entry))
    if (
      field === 'progress' &&
      ((preview && preview.id >= event.id) ||
        events.some((entry) => toolUpdateField(entry) === 'result' && isSameCall(entry)))
    )
      return events
    if (preview) events = events.filter((entry) => entry !== preview)
  }
  const last = events.at(-1)
  if (!last || last.id < event.id) return [...events, event]
  let low = 0
  let high = events.length
  while (low < high) {
    const middle = (low + high) >>> 1
    if (events[middle].id < event.id) low = middle + 1
    else high = middle
  }
  if (events[low]?.id === event.id) return events
  return [...events.slice(0, low), event, ...events.slice(low)]
}

export function restoreLoadedToolHistory(
  summaries: readonly ToolHistorySummary[],
  previous: readonly HistoryRecord[],
) {
  const toolsByRun = new Map(
    summaries.map((summary) => [summary.runId, { summary, events: [] as HistoryRecord[] }]),
  )
  if (toolsByRun.size) {
    for (const event of previous) {
      const group = toolsByRun.get(event.runId)
      if (group && event.id <= group.summary.throughEventId && event.kind.startsWith('tool_'))
        group.events.push(event)
    }
  }
  const restored: HistoryRecord[] = []
  const remaining: ToolHistorySummary[] = []
  for (const { summary, events } of toolsByRun.values()) {
    if (events.length === summary.eventCount && events.at(-1)?.id === summary.throughEventId)
      restored.push(...events)
    else remaining.push(summary)
  }
  return { restored, remaining }
}

export function isWorkspaceChange(event: HistoryRecord) {
  return event.kind === 'diff' || event.kind === 'diff_summary' || event.kind === 'diff_unavailable'
}
