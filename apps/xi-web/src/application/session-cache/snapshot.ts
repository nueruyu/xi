import type {
  InitialConversationSnapshot,
  LiveHistoryBatch,
  SessionSearchEntries,
} from '@/application/read-models'
import {
  appendHistoryRecord,
  isAssistantMessage,
  isWorkspaceChange,
  type HistoryRecord,
} from '@/domain/history'
import { retainInstructionText } from './message-text'
import { boundConversation } from './conversation-page'

export type CachedSession = Omit<InitialConversationSnapshot, 'coveredRunIds'> & {
  runUpdateCursor: number
  runIdsWithLoadedHistory: readonly string[]
}

export function receiveLiveHistory(
  snapshot: CachedSession,
  { events, receivedThrough }: LiveHistoryBatch,
): CachedSession {
  const known = new Set(snapshot.runs.map((run) => run.id))
  const visible = events.filter((event) => known.has(event.runId) || isWorkspaceChange(event))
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
