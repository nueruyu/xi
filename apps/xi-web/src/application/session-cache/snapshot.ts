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
  const events = snapshot.events.slice()
  if (events.some((event) => event.textDeferred)) {
    const loaded = new Map(
      current.events
        .filter(
          (e) => (!e.textDeferred || e.searchCharacters !== undefined) && isAssistantMessage(e),
        )
        .map((e) => [e.id, e]),
    )
    for (let i = 0; i < events.length; i++) {
      if (events[i].textDeferred) events[i] = loaded.get(events[i].id) ?? events[i]
    }
  }
  const pending = current.events.filter((event) => event.id > cursor)
  const newerRuns = current.runsCursor !== undefined && current.runsCursor > cursor
  const archived = new Set(current.loadedActivityRuns?.filter((id) => !recent.has(id)))
  const known = mergeArchivedActivity(
    retainLoadedTools(events, current.events),
    current.events.filter((event) => archived.has(event.runId) && event.id <= cursor),
  )
  return {
    ...snapshot,
    runs: newerRuns ? current.runs : retainInstructionText(snapshot.runs, current.runs),
    sessionUsage: newerRuns ? current.sessionUsage : snapshot.sessionUsage,
    runsCursor: newerRuns ? current.runsCursor : cursor,
    events: pending.reduce(appendActivity, known),
    eventCursor: Math.max(cursor, sessionEventCursor(current)),
    loadedActivityRuns: [...archived, ...recent],
  }
}
