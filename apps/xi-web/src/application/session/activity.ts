import type { Activity } from '@/domain/run'

export function appendActivity(events: readonly Activity[], event: Activity): readonly Activity[] {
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

export function latestDiffs(events: readonly Activity[]): ReadonlyMap<string, Activity> {
  const diffs = new Map<string, Activity>()
  for (const event of events) {
    if (event.repository && (event.kind === 'diff' || event.kind === 'diff_unavailable')) {
      diffs.set(event.repository, event)
    }
  }
  return diffs
}

export function activityByRun(events: readonly Activity[]): ReadonlyMap<string, readonly Activity[]> {
  const groups = new Map<string, Activity[]>()
  for (const event of events) {
    const group = groups.get(event.runId)
    if (group) group.push(event)
    else groups.set(event.runId, [event])
  }
  for (const [id, group] of groups) {
    const finalText = new Set(group.filter(event => event.kind === 'completed').map(event => event.text))
    if (finalText.size) {
      groups.set(id, group.filter(event => event.kind !== 'text' || !finalText.has(event.text)))
    }
  }
  return groups
}
