import type { Activity } from '@/domain/session'

export function appendActivity(events: readonly Activity[], event: Activity): readonly Activity[] {
  if (events.some((item) => item.id === event.id)) return events
  return [...events, event].sort((left, right) => left.id - right.id)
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
