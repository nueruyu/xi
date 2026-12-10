import { HttpError, type ApiSchemas, type SessionHistoryApi } from '@xi/api-client'
import {
  type ConversationRequest,
  type FullSessionHistory,
  type InitialConversationSnapshot,
  type LiveHistoryBatch,
  type MessageTextPart,
  type RunHistoryPage,
  type SessionSearchEntries,
  type SessionSnapshot,
} from '@/application/read-models'
import { toHistoryRecord, toRun, toSession, toSessionUsage } from '@/application/api-mapping'
import type { MessageRef, ToolHistoryCounts, ToolHistorySummary } from '@/domain/history'

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
}

function readToolHistoryCounts(value: unknown): ToolHistoryCounts | undefined {
  if (value === null || typeof value !== 'object') return
  const { calls, failed, cancelled, interrupted } = value as Record<string, unknown>
  if (isCount(calls) && isCount(failed) && isCount(cancelled) && isCount(interrupted))
    return { calls, failed, cancelled, interrupted }
}

function readToolHistoryDetail(
  detail: string | null,
): Pick<ToolHistorySummary, 'counts' | 'groups'> {
  if (!detail) return {}
  try {
    const value: unknown = JSON.parse(detail)
    if (value === null || typeof value !== 'object') return {}
    const { groups } = value as Record<string, unknown>
    const counts = readToolHistoryCounts(value)
    if (!Array.isArray(groups)) return { counts }
    const parsed = []
    for (const group of groups as unknown[]) {
      if (group === null || typeof group !== 'object') return { counts }
      const { id, first_event_id: firstEventId } = group as Record<string, unknown>
      const groupCounts = readToolHistoryCounts(group)
      if (!isCount(id) || id < 1 || !isCount(firstEventId) || firstEventId < 1 || !groupCounts)
        return { counts }
      parsed.push({ id, firstEventId, counts: groupCounts })
    }
    return { counts, groups: parsed }
  } catch {
    // Keep the transcript readable if grouping metadata is malformed.
    return {}
  }
}

export async function readInitialSnapshot(
  api: Pick<SessionHistoryApi, 'getConversation'>,
  id: string,
): Promise<InitialConversationSnapshot> {
  return readConversationPage(api, id, { direction: 'latest' })
}

export async function readConversationPage(
  api: Pick<SessionHistoryApi, 'getConversation'>,
  id: string,
  request: ConversationRequest,
): Promise<InitialConversationSnapshot> {
  const data = await api.getConversation(id, {
    run_page: request.direction,
    run_anchor: 'anchor' in request ? request.anchor : undefined,
  })
  const snapshot = toSnapshot(data)
  const page = data.conversation_page
  const start = data.conversation_start
  // Deferred tool summaries are not individual event records.
  const toolHistorySummaries = snapshot.events
    .filter((event) => event.kind === 'tool_history')
    .map((event) => ({
      runId: event.runId,
      throughEventId: event.id,
      eventCount: Number(event.text),
      ...readToolHistoryDetail(event.detail),
    }))
  return {
    ...snapshot,
    conversationPage: {
      firstRunNumber: page.first_run_number,
      totalRuns: page.total_runs,
      current:
        page.active_run_id && page.active_status
          ? { id: page.active_run_id, status: page.active_status }
          : undefined,
      queuedCount: page.queued_runs,
    },
    events: snapshot.events.filter((event) => event.kind !== 'tool_history'),
    coveredRunIds: start.covered_run_ids,
    liveResumeCursor: start.live_resume_cursor,
    toolHistorySummaries,
  }
}

export async function readSessionSearchEntries(
  api: Pick<SessionHistoryApi, 'getSessionSearchIndex'>,
  id: string,
): Promise<SessionSearchEntries> {
  const data = await api.getSessionSearchIndex(id)
  return toHistoryIndex(data)
}

export async function readChangeIndex(
  api: Pick<SessionHistoryApi, 'getSessionChangesIndex'>,
  id: string,
) {
  return toHistoryIndex(await api.getSessionChangesIndex(id))
}

export async function readFullSessionHistory(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
): Promise<FullSessionHistory> {
  return { ...toSnapshot(await api.getSession(id)), scope: 'full' }
}

function toHistoryIndex(data: ApiSchemas['SessionHistoryIndexResponse']): SessionSearchEntries {
  return { runs: data.runs.map(toRun), events: data.events.map(toHistoryRecord) }
}

function toSnapshot(data: ApiSchemas['GetSessionResponse']): SessionSnapshot {
  return {
    ...toHistoryIndex(data),
    session: toSession(data.session),
    sessionUsage: toSessionUsage(data.session_usage),
  }
}

export async function readRunHistoryPage(
  api: SessionHistoryApi,
  id: string,
  runIds: readonly string[],
  after: number,
): Promise<RunHistoryPage> {
  const page = await api.readArchivedActivity(id, { run_ids: [...runIds], cursor: after })
  return { events: page.events.map(toHistoryRecord), nextCursor: page.next_cursor }
}

export async function readLiveCatchUpPage(
  api: SessionHistoryApi,
  id: string,
  after: number,
): Promise<LiveHistoryBatch | null> {
  try {
    const data = await api.listActivity(id, { cursor: after })
    const events = data.events.map(toHistoryRecord)
    return { events, receivedThrough: events.at(-1)?.id ?? after }
  } catch (error) {
    if (error instanceof HttpError && error.status === 404) return null
    throw error
  }
}

export async function getToolPage(
  api: Pick<SessionHistoryApi, 'getToolActivity'>,
  id: string,
  runId: string,
  after: number,
  through: number,
) {
  const data = await api.getToolActivity(id, runId, { cursor: after, through })
  return data.events.map(toHistoryRecord)
}

export async function readMessageText(
  api: SessionHistoryApi,
  id: string,
  refs: readonly MessageRef[],
  part: MessageTextPart,
) {
  const events = refs.filter((ref): ref is number => typeof ref === 'number')
  const instructions = refs.filter((ref): ref is string => typeof ref === 'string')
  const result = new Map<MessageRef, string | null>()
  if (events.length) {
    const data = await (part === 'characters'
      ? api.getMessageCharacters(id, { ids: events, bucketed: true })
      : api.getMessageBodies(id, { ids: events }))
    for (const [key, value] of Object.entries(data)) result.set(Number(key), value)
  }
  if (instructions.length) {
    const data = await api.getInstructionText(id, {
      ids: instructions,
      characters_only: part === 'characters',
      bucketed: part === 'characters',
    })
    for (const [key, value] of Object.entries(data)) result.set(key, value)
  }
  return result
}
