import type {
  ArchivedRunHistory,
  InitialConversationSnapshot,
  LiveHistoryBatch,
  SessionSearchEntries,
  SessionSnapshot,
} from '@/application/read-models'
import type { Run, SessionUsage } from '@/domain/run'
import {
  appendHistoryRecord,
  isAssistantMessage,
  restoreLoadedToolHistory,
  isWorkspaceChange,
  type HistoryRecord,
  type ToolHistorySummary,
} from '@/domain/history'
import { retainInstructionText } from './message-text'
import { boundConversation, reconcilePagedSnapshot } from './conversation-page'

export type CachedSession = SessionSnapshot & {
  liveResumeCursor: number
  runUpdateCursor: number
  runIdsWithLoadedHistory: readonly string[]
  toolHistorySummaries: readonly ToolHistorySummary[]
}

export function receiveLiveHistory(
  snapshot: CachedSession,
  { events, receivedThrough }: LiveHistoryBatch,
): CachedSession {
  const known = snapshot.conversationPage ? new Set(snapshot.runs.map((run) => run.id)) : null
  const visible = known
    ? events.filter((event) => known.has(event.runId) || isWorkspaceChange(event))
    : events
  return boundConversation({
    ...snapshot,
    events: visible.reduce(appendHistoryRecord, snapshot.events),
    liveResumeCursor: Math.max(snapshot.liveResumeCursor, receivedThrough),
  })
}

export function mergeRunHistoryRecords(
  current: readonly HistoryRecord[],
  archive: readonly HistoryRecord[],
): readonly HistoryRecord[] {
  if (!archive.length) return current
  const byId = new Map(archive.map((event) => [event.id, event]))
  for (const event of current) byId.set(event.id, event)
  return [...byId.values()].sort((a, b) => a.id - b.id)
}

export function restoreDeferredMessages(
  events: readonly HistoryRecord[],
  previous: readonly HistoryRecord[],
): readonly HistoryRecord[] {
  if (!events.some((event) => event.textDeferred)) return events
  const previousMessages = new Map<number, HistoryRecord>()
  for (const event of previous) {
    if (
      (isAssistantMessage(event) || event.kind === 'completed') &&
      (!event.textDeferred || event.searchCharacters !== undefined)
    )
      previousMessages.set(event.id, event)
  }
  return events.map((event) => {
    if (!event.textDeferred) return event
    const known = previousMessages.get(event.id)
    if (!known || (known.textDeferred && event.searchCharacters !== undefined)) return event
    return known
  })
}

export function recordArchivedRunHistory(
  snapshot: CachedSession,
  archive: ArchivedRunHistory,
): CachedSession {
  return {
    ...snapshot,
    events: mergeRunHistoryRecords(snapshot.events, archive.events),
    runIdsWithLoadedHistory: [...new Set([...snapshot.runIdsWithLoadedHistory, ...archive.runIds])],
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
  incoming: InitialConversationSnapshot,
  current?: CachedSession,
): CachedSession {
  if (incoming.conversationPage) return reconcilePagedSnapshot(incoming, current)
  const { coveredRunIds, liveResumeCursor, toolHistorySummaries, ...snapshot } = incoming
  if (!current)
    return {
      ...snapshot,
      liveResumeCursor,
      runUpdateCursor: liveResumeCursor,
      runIdsWithLoadedHistory: coveredRunIds,
      toolHistorySummaries,
    }
  const refreshed = restoreDeferredMessages(snapshot.events, current.events)
  const covered = new Set(coveredRunIds)
  const archivedRuns = new Set(current.runIdsWithLoadedHistory.filter((id) => !covered.has(id)))
  const archive = current.events.filter(
    (event) => archivedRuns.has(event.runId) && event.id <= liveResumeCursor,
  )
  const afterSnapshot = current.events.filter((event) => event.id > liveResumeCursor)
  const keepCurrentRuns = current.runUpdateCursor > liveResumeCursor
  const tools = restoreLoadedToolHistory(toolHistorySummaries, current.events)
  const events = mergeRunHistoryRecords(refreshed, [...archive, ...tools.restored])
  return {
    ...snapshot,
    runs: keepCurrentRuns ? current.runs : retainInstructionText(snapshot.runs, current.runs),
    sessionUsage: keepCurrentRuns ? current.sessionUsage : snapshot.sessionUsage,
    runUpdateCursor: keepCurrentRuns ? current.runUpdateCursor : liveResumeCursor,
    events: afterSnapshot.reduce(appendHistoryRecord, events),
    liveResumeCursor: Math.max(liveResumeCursor, current.liveResumeCursor),
    runIdsWithLoadedHistory: [...archivedRuns, ...covered],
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
