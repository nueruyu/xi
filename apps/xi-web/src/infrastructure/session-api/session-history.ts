import { HttpError, type GetSessionQuery, type XiApiClient } from '@xi/api-client'
import {
  type MessageTextPart,
  type SessionSnapshot,
  type SessionConnection,
  recentRunCount,
  type InitialConversationSnapshot,
  type FullSessionHistory,
  type SessionSearchEntries,
  type RunHistoryPage,
  type LiveHistoryBatch,
  type SessionHistoryGateway,
} from '@/application/ports'
import { Run, type GenerationPreview } from '@/domain/run'
import { isSearchableHistoryRecord, type HistoryRecord, type MessageRef } from '@/domain/history'
import { toHistoryRecord, toSession, toRun, toSessionUsage } from './models'

async function readMessageText(
  api: XiApiClient,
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

const closedStreamRetryMs = 3000
const compactHistory = {
  compact: true,
  defer_patch_inputs: true,
  message_window: recentRunCount,
  defer_old_instructions: true,
  defer_old_tools: true,
} satisfies GetSessionQuery

export class HttpSessionHistoryGateway implements SessionHistoryGateway {
  constructor(private readonly api: XiApiClient) {}

  async getInitialSnapshot(id: string): Promise<InitialConversationSnapshot> {
    const { snapshot, start } = await this.readSnapshot(id, {
      ...compactHistory,
      limit_activity: true,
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
    // of the event ID namespace once the response crosses the adapter.
    const toolHistorySummaries = snapshot.events
      .filter((event) => event.kind === 'tool_history')
      .map((event) => ({
        runId: event.runId,
        throughEventId: event.id,
        eventCount: Number(event.text),
      }))
    return {
      ...snapshot,
      events: snapshot.events.filter((event) => event.kind !== 'tool_history'),
      coveredRunIds,
      liveResumeCursor,
      toolHistorySummaries,
    }
  }

  async readSessionSearchEntries(id: string): Promise<SessionSearchEntries> {
    const { snapshot } = await this.readSnapshot(id, compactHistory)
    return { runs: snapshot.runs, events: snapshot.events.filter(isSearchableHistoryRecord) }
  }

  async readFullSessionHistory(id: string): Promise<FullSessionHistory> {
    const { snapshot } = await this.readSnapshot(id)
    return { ...snapshot, scope: 'full' }
  }

  private async readSnapshot(id: string, query?: GetSessionQuery) {
    const data = await this.api.getSession(id, query)
    const snapshot: SessionSnapshot = {
      session: toSession(data.session),
      sessionUsage: toSessionUsage(data.session_usage),
      runs: data.runs.map(toRun),
      events: data.events.map(toHistoryRecord),
    }
    return { snapshot, start: data.conversation_start }
  }

  async readRunHistoryPage(
    id: string,
    runIds: readonly string[],
    after: number,
  ): Promise<RunHistoryPage> {
    const page = await this.api.listActivity(id, {
      cursor: after,
      defer_patch_inputs: true,
      run_ids: [...runIds],
    })
    if (!('next_cursor' in page)) throw new Error('Invalid run history continuation.')
    return { events: page.events.map(toHistoryRecord), nextCursor: page.next_cursor }
  }

  async readLiveCatchUpPage(id: string, after: number): Promise<LiveHistoryBatch | null> {
    try {
      const data = await this.api.listActivity(id, { cursor: after, defer_patch_inputs: true })
      const events = data.events.map(toHistoryRecord)
      return { events, receivedThrough: events.at(-1)?.id ?? after }
    } catch (error) {
      if (error instanceof HttpError && error.status === 404) return null
      throw error
    }
  }

  async getToolPage(id: string, runId: string, after: number, through: number) {
    const data = await this.api.getToolActivity(id, runId, { cursor: after, through })
    return data.events.map(toHistoryRecord)
  }

  getMessageCharacters(id: string, ids: readonly MessageRef[]) {
    return readMessageText(this.api, id, ids, 'characters')
  }

  getMessageBodies(id: string, ids: readonly MessageRef[]) {
    return readMessageText(this.api, id, ids, 'body')
  }

  async getEvent(id: string, eventId: number) {
    return toHistoryRecord(await this.api.getEvent(id, eventId))
  }

  getPatch(id: string, eventId: number) {
    return this.api.getPatch(id, eventId)
  }

  subscribe(
    id: string,
    after: number,
    onEvent: (event: HistoryRecord) => void,
    onConnection?: (status: SessionConnection) => void,
    onPreview?: (preview: GenerationPreview | null) => void,
  ): () => void {
    let disconnect: () => void
    let retry: number | undefined
    let cursor = after
    const connect = () => {
      disconnect = this.api.streamEvents(
        id,
        {
          cursor,
          compact: true,
          defer_patch_inputs: true,
          include_preview: onPreview ? true : undefined,
        },
        {
          onOpen: () => onConnection?.('live'),
          onError: (closed) => {
            onPreview?.(null)
            onConnection?.('disconnected')
            // Browsers retry dropped streams, but close permanently on some HTTP errors.
            if (closed) retry = window.setTimeout(connect, closedStreamRetryMs)
          },
          onGenerationPreview: (preview) =>
            onPreview?.(
              preview && {
                runId: preview.run_id,
                text: preview.text,
                toolName: preview.tool_name ?? null,
              },
            ),
          onActivity: (event) => {
            const entry = toHistoryRecord(event)
            cursor = Math.max(cursor, entry.id)
            onEvent(entry)
          },
        },
      )
    }
    connect()
    return () => {
      window.clearTimeout(retry)
      disconnect()
    }
  }
}
