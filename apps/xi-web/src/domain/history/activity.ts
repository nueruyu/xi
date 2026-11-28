import type { Activity } from '@/domain/run'

export function appendActivity(events: readonly Activity[], event: Activity): readonly Activity[] {
  if (event.toolCallId && (event.kind === 'tool_progress' || event.kind === 'tool_result')) {
    const isSameCall = (entry: Activity) =>
      entry.toolCallId === event.toolCallId && entry.runId === event.runId
    const preview = events.find((entry) => entry.kind === 'tool_progress' && isSameCall(entry))
    if (
      event.kind === 'tool_progress' &&
      ((preview && preview.id >= event.id) ||
        events.some((entry) => entry.kind === 'tool_result' && isSameCall(entry)))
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

// Keep a tool transcript on screen when its run crosses the recent-history boundary.
export function retainLoadedTools(
  snapshot: readonly Activity[],
  previous: readonly Activity[],
): readonly Activity[] {
  const groups = new Map(
    snapshot
      .filter((event) => event.kind === 'tool_history')
      .map((marker) => [marker.runId, { marker, events: [] as Activity[] }]),
  )
  if (!groups.size) return snapshot
  for (const event of previous) {
    const group = groups.get(event.runId)
    if (
      group &&
      event.id <= group.marker.id &&
      event.kind !== 'tool_history' &&
      event.kind.startsWith('tool_')
    ) {
      group.events.push(event)
    }
  }
  const complete = new Map<number, Activity[]>()
  for (const { marker, events } of groups.values()) {
    if (events.length === Number(marker.text) && events.at(-1)?.id === marker.id)
      complete.set(marker.id, events)
  }
  return complete.size
    ? snapshot.flatMap((event) => complete.get(event.id) ?? [event]).sort((a, b) => a.id - b.id)
    : snapshot
}
