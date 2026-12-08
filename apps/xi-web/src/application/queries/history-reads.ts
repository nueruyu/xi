import { HttpError, type GetSessionQuery, type SessionHistoryApi } from '@xi/api-client'
import {
  recentRunCount,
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
import {
  isSearchableHistoryRecord,
  type MessageRef,
  type ToolHistoryCounts,
  type ToolHistorySummary,
} from '@/domain/history'
import { Run } from '@/domain/run'

const compactHistory = {
  compact: true,
  defer_patch_inputs: true,
  message_window: recentRunCount,
  defer_old_instructions: true,
  defer_old_tools: true,
} satisfies GetSessionQuery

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
    // Older servers omit grouping metadata; their transcripts can still be opened.
    return {}
  }
}

export async function readInitialSnapshot(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
): Promise<InitialConversationSnapshot> {
  return readConversationPage(api, id, { direction: 'latest' })
}

export async function readConversationPage(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
  request: ConversationRequest,
): Promise<InitialConversationSnapshot> {
  const { snapshot, start } = await readSnapshot(api, id, {
    ...compactHistory,
    limit_activity: true,
    run_page: request.direction,
    run_anchor: 'anchor' in request ? request.anchor : undefined,
  })
  // Older servers ignore limit_activity and do not send coverage metadata.
  const coveredRunIds = start?.covered_run_ids ?? [
    ...new Set([
      ...snapshot.runs.slice(-recentRunCount).map((run) => run.id),
      ...snapshot.runs.filter(Run.isActive).map((run) => run.id),
    ]),
  ]
  const liveResumeCursor = start?.live_resume_cursor ?? snapshot.events.at(-1)?.id ?? 0
  // The wire format encodes legacy summaries as pseudo-events. Keep them out
  // of the event ID namespace when constructing the Web snapshot.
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
    events: snapshot.events.filter((event) => event.kind !== 'tool_history'),
    coveredRunIds,
    liveResumeCursor,
    toolHistorySummaries,
  }
}

export async function readSessionSearchEntries(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
): Promise<SessionSearchEntries> {
  const { snapshot } = await readSnapshot(api, id, compactHistory)
  return { runs: snapshot.runs, events: snapshot.events.filter(isSearchableHistoryRecord) }
}

export async function readChangeIndex(api: Pick<SessionHistoryApi, 'getSession'>, id: string) {
  const { snapshot } = await readSnapshot(api, id, { changes_index: true })
  return snapshot
}

export async function readFullSessionHistory(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
): Promise<FullSessionHistory> {
  const { snapshot } = await readSnapshot(api, id)
  return { ...snapshot, scope: 'full' }
}

async function readSnapshot(
  api: Pick<SessionHistoryApi, 'getSession'>,
  id: string,
  query?: GetSessionQuery,
) {
  const data = await api.getSession(id, query)
  const page = data.conversation_page
  const snapshot: SessionSnapshot = {
    conversationPage: page
      ? {
          firstRunNumber: page.first_run_number,
          totalRuns: page.total_runs,
          current:
            page.active_run_id && page.active_status
              ? { id: page.active_run_id, status: page.active_status }
              : undefined,
          queuedCount: page.queued_runs,
        }
      : undefined,
    session: toSession(data.session),
    sessionUsage: toSessionUsage(data.session_usage),
    runs: data.runs.map(toRun),
    events: data.events.map(toHistoryRecord),
  }
  return { snapshot, start: data.conversation_start }
}

export async function readRunHistoryPage(
  api: SessionHistoryApi,
  id: string,
  runIds: readonly string[],
  after: number,
): Promise<RunHistoryPage> {
  const page = await api.listActivity(id, {
    cursor: after,
    defer_patch_inputs: true,
    run_ids: [...runIds],
  })
  if (!('next_cursor' in page)) throw new Error('Invalid run history continuation.')
  return { events: page.events.map(toHistoryRecord), nextCursor: page.next_cursor }
}

export async function readLiveCatchUpPage(
  api: SessionHistoryApi,
  id: string,
  after: number,
): Promise<LiveHistoryBatch | null> {
  try {
    const data = await api.listActivity(id, { cursor: after, defer_patch_inputs: true })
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
    try {
      const data = await (part === 'characters'
        ? api.getMessageCharacters(id, { ids: events, bucketed: true })
        : api.getMessageBodies(id, { ids: events }))
      for (const [key, value] of Object.entries(data)) result.set(Number(key), value)
    } catch (error) {
      if (
        part !== 'characters' ||
        !(error instanceof HttpError) ||
        (error.status !== 404 && error.status !== 405)
      )
        throw error
      for (const eventId of events) result.set(eventId, null)
    }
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
