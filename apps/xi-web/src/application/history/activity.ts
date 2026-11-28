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

export function reviewChanges(events: readonly Activity[]) {
  const workspace = new Map<string, Activity>()
  const runs = new Map<string, Map<string, Activity>>()
  for (const event of events) {
    const repo = event.repository
    if (!repo) continue
    if (event.kind === 'diff' || event.kind === 'diff_unavailable') {
      workspace.set(repo, event)
    } else if (event.kind === 'run_diff' || event.kind === 'run_diff_unavailable') {
      const snapshot = runs.get(event.runId) ?? new Map<string, Activity>()
      let change = event
      if (event.kind === 'run_diff' && event.detail === 'workspace') {
        const sameRun = workspace.get(repo)
        change =
          sameRun?.runId === event.runId && sameRun.kind === 'diff'
            ? sameRun
            : {
                ...event,
                kind: 'run_diff_unavailable',
                text: 'The associated workspace snapshot is unavailable.',
              }
      }
      snapshot.set(repo, change)
      runs.set(event.runId, snapshot)
    }
  }
  return { workspace, runs }
}

export interface TranscriptEntry extends Activity {
  progress?: Activity
  result?: Activity
}

export function activityByRun(
  events: readonly Activity[],
): ReadonlyMap<string, readonly TranscriptEntry[]> {
  const groups = new Map<string, TranscriptEntry[]>()
  for (const event of events) {
    const group = groups.get(event.runId)
    if (group) group.push(event)
    else groups.set(event.runId, [event])
  }
  for (const [id, group] of groups) {
    const finalText = new Set(
      group.filter((event) => event.kind === 'completed').map((event) => event.text),
    )
    const calls = new Map<string, TranscriptEntry>()
    const entries: TranscriptEntry[] = []
    for (const event of group) {
      if (event.kind === 'text' && !event.textDeferred && finalText.has(event.text)) continue
      if (event.toolCallId && event.kind === 'tool_call') {
        const call = { ...event }
        calls.set(event.toolCallId, call)
        entries.push(call)
      } else if (event.toolCallId && event.kind === 'tool_progress') {
        const call = calls.get(event.toolCallId)
        if (call?.text === event.text) call.progress = event
      } else if (
        event.toolCallId &&
        (event.kind === 'tool_result' || event.kind === 'tool_error')
      ) {
        const call = calls.get(event.toolCallId)
        if (call?.text === event.text) call.result = event
        else entries.push(event)
      } else entries.push(event)
    }
    groups.set(id, entries)
  }
  return groups
}
