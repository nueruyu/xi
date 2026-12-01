import { recentRunWindowSize, type SessionSnapshot } from '@/application/ports'
import type { Run, SessionUsage } from '@/domain/run'
import {
  appendActivity,
  isAssistantMessage,
  retainLoadedTools,
  type Activity,
} from '@/domain/history'
import { retainInstructionText } from './message-text'

export type CachedSession = SessionSnapshot & {
  eventCursor?: number
  runsCursor?: number
  loadedActivityRuns?: readonly string[]
}

// Reading old runs does not move the live-stream resume cursor.
export function sessionEventCursor(snapshot: CachedSession | undefined): number {
  return snapshot?.eventCursor ?? snapshot?.events.at(-1)?.id ?? 0
}

export function receiveActivity(
  snapshot: CachedSession,
  events: readonly Activity[],
): CachedSession {
  const last = events.at(-1)
  if (!last) return snapshot
  return {
    ...snapshot,
    events: events.reduce(appendActivity, snapshot.events),
    eventCursor: Math.max(sessionEventCursor(snapshot), last.id),
  }
}

export function mergeArchivedActivity(
  current: readonly Activity[],
  archive: readonly Activity[],
): readonly Activity[] {
  if (!archive.length) return current
  const byId = new Map(archive.map((event) => [event.id, event]))
  for (const event of current) byId.set(event.id, event)
  return [...byId.values()].sort((a, b) => a.id - b.id)
}

export function restoreDeferredMessages(
  events: readonly Activity[],
  previous: readonly Activity[],
): readonly Activity[] {
  if (!events.some((event) => event.textDeferred)) return events
  const previousMessages = new Map<number, Activity>()
  for (const event of previous) {
    if (isAssistantMessage(event) && (!event.textDeferred || event.searchCharacters !== undefined))
      previousMessages.set(event.id, event)
  }
  return events.map((event) => {
    if (!event.textDeferred) return event
    const known = previousMessages.get(event.id)
    if (!known || (known.textDeferred && event.searchCharacters !== undefined)) return event
    return known
  })
}

export function recordArchivedActivity(
  snapshot: CachedSession,
  runIds: readonly string[],
  events: readonly Activity[],
  searchIndex: readonly Activity[] = [],
): CachedSession {
  const restored = restoreDeferredMessages(events, searchIndex)
  return {
    ...snapshot,
    events: mergeArchivedActivity(snapshot.events, restored),
    loadedActivityRuns: [...new Set([...(snapshot.loadedActivityRuns ?? []), ...runIds])],
  }
}

export function mergeRunPage(
  current: CachedSession | undefined,
  page: { runs: readonly Run[]; partial: boolean; cursor: number; sessionUsage?: SessionUsage },
) {
  const { runs, partial, cursor } = page
  if (!current || (current.runsCursor ?? 0) > cursor) return current
  if (!partial) return { ...current, runs, runsCursor: cursor, sessionUsage: page.sessionUsage }
  const remaining = new Map(runs.map((run) => [run.id, run]))
  const updated = current.runs.map((run) => {
    const changed = remaining.get(run.id)
    remaining.delete(run.id)
    return changed ?? run
  })
  return {
    ...current,
    runs: [...updated, ...remaining.values()],
    runsCursor: cursor,
    sessionUsage: page.sessionUsage,
  }
}

export function reconcileSnapshot(
  snapshot: SessionSnapshot,
  current?: CachedSession,
): CachedSession {
  const cursor = snapshot.events.at(-1)?.id ?? 0
  const recent = new Set(snapshot.runs.slice(-recentRunWindowSize).map((run) => run.id))
  if (!current)
    return { ...snapshot, eventCursor: cursor, runsCursor: cursor, loadedActivityRuns: [...recent] }
  const refreshed = restoreDeferredMessages(snapshot.events, current.events)
  const archivedRuns = new Set(current.loadedActivityRuns?.filter((id) => !recent.has(id)))
  const archive = current.events.filter(
    (event) => archivedRuns.has(event.runId) && event.id <= cursor,
  )
  const afterSnapshot = current.events.filter((event) => event.id > cursor)
  const keepCurrentRuns = (current.runsCursor ?? 0) > cursor
  const events = mergeArchivedActivity(retainLoadedTools(refreshed, current.events), archive)
  return {
    ...snapshot,
    runs: keepCurrentRuns ? current.runs : retainInstructionText(snapshot.runs, current.runs),
    sessionUsage: keepCurrentRuns ? current.sessionUsage : snapshot.sessionUsage,
    runsCursor: keepCurrentRuns ? current.runsCursor : cursor,
    events: afterSnapshot.reduce(appendActivity, events),
    eventCursor: Math.max(cursor, sessionEventCursor(current)),
    loadedActivityRuns: [...archivedRuns, ...recent],
  }
}
