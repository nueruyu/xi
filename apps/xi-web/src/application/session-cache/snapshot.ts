import type {
  ArchivedRunActivity,
  InitialConversationSnapshot,
  LiveActivityBatch,
  SessionSearchEntries,
  SessionSnapshot,
} from '@/application/ports'
import type { Run, SessionUsage } from '@/domain/run'
import {
  appendActivity,
  isAssistantMessage,
  restoreLoadedToolHistory,
  type Activity,
  type ToolHistorySummary,
} from '@/domain/history'
import { retainInstructionText } from './message-text'

export type CachedSession = SessionSnapshot & {
  liveResumeCursor: number
  runUpdateCursor: number
  runIdsWithLoadedActivity: readonly string[]
  toolHistorySummaries: readonly ToolHistorySummary[]
}

export function receiveLiveActivity(
  snapshot: CachedSession,
  { events, receivedThrough }: LiveActivityBatch,
): CachedSession {
  return {
    ...snapshot,
    events: events.reduce(appendActivity, snapshot.events),
    liveResumeCursor: Math.max(snapshot.liveResumeCursor, receivedThrough),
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
  archive: ArchivedRunActivity,
): CachedSession {
  return {
    ...snapshot,
    events: mergeArchivedActivity(snapshot.events, archive.events),
    runIdsWithLoadedActivity: [
      ...new Set([...snapshot.runIdsWithLoadedActivity, ...archive.runIds]),
    ],
    toolHistorySummaries: snapshot.toolHistorySummaries.filter(
      (group) => !archive.runIds.includes(group.runId),
    ),
  }
}

export function mergeRunPage(
  current: CachedSession | undefined,
  page: { runs: readonly Run[]; partial: boolean; cursor: number; sessionUsage?: SessionUsage },
) {
  const { runs, partial, cursor } = page
  if (!current || current.runUpdateCursor > cursor) return current
  if (!partial)
    return { ...current, runs, runUpdateCursor: cursor, sessionUsage: page.sessionUsage }
  const remaining = new Map(runs.map((run) => [run.id, run]))
  const updated = current.runs.map((run) => {
    const changed = remaining.get(run.id)
    remaining.delete(run.id)
    return changed ?? run
  })
  return {
    ...current,
    runs: [...updated, ...remaining.values()],
    runUpdateCursor: cursor,
    sessionUsage: page.sessionUsage,
  }
}

export function reconcileInitialSnapshot(
  {
    coveredRunIds,
    liveResumeCursor,
    toolHistorySummaries,
    ...snapshot
  }: InitialConversationSnapshot,
  current?: CachedSession,
): CachedSession {
  if (!current)
    return {
      ...snapshot,
      liveResumeCursor,
      runUpdateCursor: liveResumeCursor,
      runIdsWithLoadedActivity: coveredRunIds,
      toolHistorySummaries,
    }
  const refreshed = restoreDeferredMessages(snapshot.events, current.events)
  const covered = new Set(coveredRunIds)
  const archivedRuns = new Set(current.runIdsWithLoadedActivity.filter((id) => !covered.has(id)))
  const archive = current.events.filter(
    (event) => archivedRuns.has(event.runId) && event.id <= liveResumeCursor,
  )
  const afterSnapshot = current.events.filter((event) => event.id > liveResumeCursor)
  const keepCurrentRuns = current.runUpdateCursor > liveResumeCursor
  const tools = restoreLoadedToolHistory(toolHistorySummaries, current.events)
  const events = mergeArchivedActivity(refreshed, [...archive, ...tools.restored])
  return {
    ...snapshot,
    runs: keepCurrentRuns ? current.runs : retainInstructionText(snapshot.runs, current.runs),
    sessionUsage: keepCurrentRuns ? current.sessionUsage : snapshot.sessionUsage,
    runUpdateCursor: keepCurrentRuns ? current.runUpdateCursor : liveResumeCursor,
    events: afterSnapshot.reduce(appendActivity, events),
    liveResumeCursor: Math.max(liveResumeCursor, current.liveResumeCursor),
    runIdsWithLoadedActivity: [...archivedRuns, ...covered],
    toolHistorySummaries: tools.remaining,
  }
}

export function reconcileSearchEntries(
  entries: SessionSearchEntries,
  previous?: SessionSearchEntries,
): SessionSearchEntries {
  if (!previous) return entries
  return {
    runs: retainInstructionText(entries.runs, previous.runs),
    events: restoreDeferredMessages(entries.events, previous.events),
  }
}
