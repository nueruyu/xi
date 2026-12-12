import type { RunPage, LiveHistoryBatch, SearchableMessages } from '@/application/read-models'
import type { GenerationPreview } from '@/domain/run'
import {
  appendHistoryRecord,
  isAssistantMessage,
  isWorkspaceChange,
  type HistoryRecord,
} from '@/domain/history'
import { retainInstructionText } from './message-text'
import { boundRunCache } from './run-page'

export type CachedSession = Omit<RunPage, 'coveredRunIds'> & {
  preview?: GenerationPreview | null
  runUpdateCursor: number
  runIdsWithLoadedHistory: readonly string[]
}

const terminalEvents = new Set(['completed', 'failed', 'stopped', 'interrupted', 'cancelled'])

export function receiveGenerationPreview(
  snapshot: CachedSession,
  preview: GenerationPreview | null,
): CachedSession {
  if (
    preview?.outputId &&
    snapshot.events.some(
      (event) => event.runId === preview.runId && event.outputId === preview.outputId,
    )
  )
    return snapshot
  return { ...snapshot, preview }
}

function endsPreview(preview: GenerationPreview, event: HistoryRecord) {
  if (preview.runId !== event.runId) return false
  return (
    terminalEvents.has(event.kind) ||
    (preview.kind === 'reasoning' && event.kind === 'reasoning') ||
    (preview.outputId !== undefined && event.outputId === preview.outputId)
  )
}

export function receiveLiveHistory(
  snapshot: CachedSession,
  { events, receivedThrough }: LiveHistoryBatch,
): CachedSession {
  const known = new Set(snapshot.runs.map((run) => run.id))
  const visible = events.filter(
    (event) =>
      !['tool_output_summary', 'tool_execution_summarized'].includes(event.kind) &&
      (known.has(event.runId) || isWorkspaceChange(event)),
  )
  const preview = snapshot.preview
  return boundRunCache({
    ...snapshot,
    preview: preview && events.some((event) => endsPreview(preview, event)) ? null : preview,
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

export function reconcileSearchableMessages(
  entries: SearchableMessages,
  previous?: SearchableMessages,
): SearchableMessages {
  if (!previous) return entries
  return {
    runs: retainInstructionText(entries.runs, previous.runs),
    events: restoreDeferredMessages(entries.events, previous.events),
  }
}
