import {
  type MessageTextPart,
  type SessionSnapshot,
  type SessionConnection,
  recentRunWindowSize,
  type InitialConversationSnapshot,
  type FullSessionHistory,
  type SessionSearchEntries,
  type RunHistoryPage,
  type LiveActivityBatch,
  type SessionHistoryGateway,
} from '@/application/ports'
import { Run, type GenerationPreview } from '@/domain/run'
import { isSearchableActivity, type Activity, type MessageRef } from '@/domain/history'
import {
  toActivity,
  toSession,
  toRun,
  toSessionUsage,
  type SessionUsageDTO,
  type RunDTO,
  type RunEventDTO,
  type SessionDTO,
} from './models'
import { request, HttpError } from '@/infrastructure/http'
import { sessionPath } from './path'

async function readMessageText(id: string, refs: readonly MessageRef[], part: MessageTextPart) {
  const events = refs.filter((ref): ref is number => typeof ref === 'number')
  const instructions = refs.filter((ref): ref is string => typeof ref === 'string')
  const result = new Map<MessageRef, string | null>()
  if (events.length) {
    const params = new URLSearchParams(events.map((eventId) => ['ids', String(eventId)]))
    if (part === 'characters') params.set('bucketed', 'true')
    try {
      const data = await request<Record<string, string | null>>(
        `${sessionPath(id)}/${part === 'characters' ? 'message-characters' : 'message-bodies'}?${params}`,
      )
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
    const data = await request<Record<string, string | null>>(
      `${sessionPath(id)}/instruction-text`,
      'POST',
      {
        ids: instructions,
        characters_only: part === 'characters',
        bucketed: part === 'characters',
      },
    )
    for (const [key, value] of Object.entries(data)) result.set(key, value)
  }
  return result
}

const closedStreamRetryMs = 3000
const compactHistory = `?compact=true&defer_patch_inputs=true&message_window=${recentRunWindowSize}&defer_old_instructions=true`

interface ConversationStartDTO {
  covered_run_ids: string[]
  live_resume_cursor: number
}

export class HttpSessionHistoryGateway implements SessionHistoryGateway {
  async getInitialSnapshot(id: string): Promise<InitialConversationSnapshot> {
    const { snapshot, start } = await this.readSnapshot(
      id,
      compactHistory + '&defer_old_tools=true&limit_activity=true',
    )
    // Older servers ignore limit_activity and do not send coverage metadata.
    const coveredRunIds = start?.covered_run_ids ?? [
      ...new Set([
        ...snapshot.runs.slice(-recentRunWindowSize).map((run) => run.id),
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
    const { snapshot } = await this.readSnapshot(id, compactHistory + '&defer_old_tools=true')
    return { runs: snapshot.runs, events: snapshot.events.filter(isSearchableActivity) }
  }

  async readFullSessionHistory(id: string): Promise<FullSessionHistory> {
    const { snapshot } = await this.readSnapshot(id, '')
    return { ...snapshot, scope: 'full' }
  }

  private async readSnapshot(id: string, query: string) {
    const data = await request<{
      session: SessionDTO
      runs: RunDTO[]
      session_usage?: SessionUsageDTO
      events: RunEventDTO[]
      conversation_start?: ConversationStartDTO
    }>(sessionPath(id) + query)
    const snapshot: SessionSnapshot = {
      session: toSession(data.session),
      sessionUsage: toSessionUsage(data.session_usage),
      runs: data.runs.map(toRun),
      events: data.events.map(toActivity),
    }
    return { snapshot, start: data.conversation_start }
  }

  async readRunHistoryPage(
    id: string,
    runIds: readonly string[],
    after: number,
  ): Promise<RunHistoryPage> {
    const params = activityQuery(after)
    for (const runId of runIds) params.append('run_ids', runId)
    const page = await request<{ events: RunEventDTO[]; next_cursor: number | null }>(
      `${sessionPath(id)}/activity?${params}`,
    )
    return { events: page.events.map(toActivity), nextCursor: page.next_cursor }
  }

  async readLiveCatchUpPage(id: string, after: number): Promise<LiveActivityBatch | null> {
    const params = activityQuery(after)
    try {
      const data = await request<{ events: RunEventDTO[] }>(`${sessionPath(id)}/activity?${params}`)
      const events = data.events.map(toActivity)
      return { events, receivedThrough: events.at(-1)?.id ?? after }
    } catch (error) {
      if (error instanceof HttpError && error.status === 404) return null
      throw error
    }
  }

  async getToolPage(id: string, runId: string, after: number, through: number) {
    const url = `${sessionPath(id)}/runs/${encodeURIComponent(runId)}/tools?cursor=${after}&through=${through}`
    const data = await request<{ events: RunEventDTO[] }>(url)
    return data.events.map(toActivity)
  }

  getMessageCharacters(id: string, ids: readonly MessageRef[]) {
    return readMessageText(id, ids, 'characters')
  }

  getMessageBodies(id: string, ids: readonly MessageRef[]) {
    return readMessageText(id, ids, 'body')
  }

  async getEvent(id: string, eventId: number) {
    return toActivity(await request<RunEventDTO>(`${sessionPath(id)}/events/${eventId}`))
  }

  getPatch(id: string, eventId: number) {
    return request<string>(`${sessionPath(id)}/patches/${eventId}`)
  }

  subscribe(
    id: string,
    after: number,
    onEvent: (event: Activity) => void,
    onConnection?: (status: SessionConnection) => void,
    onPreview?: (preview: GenerationPreview | null) => void,
  ): () => void {
    let source: EventSource
    let retry: number | undefined
    let cursor = after
    function connect() {
      const previews = onPreview ? '&include_preview=true' : ''
      source = new EventSource(
        `/api${sessionPath(id)}/events?cursor=${cursor}&compact=true&defer_patch_inputs=true${previews}`,
      )
      source.onopen = () => onConnection?.('live')
      source.onerror = () => {
        onPreview?.(null)
        onConnection?.('disconnected')
        // Browsers retry dropped streams, but close permanently on some HTTP errors.
        if (source.readyState === EventSource.CLOSED)
          retry = window.setTimeout(connect, closedStreamRetryMs)
      }
      source.addEventListener('generation_preview', (event: MessageEvent<string>) => {
        const data = JSON.parse(event.data) as {
          run_id: string
          text: string
          tool_name: string | null
        } | null
        onPreview?.(data && { runId: data.run_id, text: data.text, toolName: data.tool_name })
      })
      source.addEventListener('activity', (event: MessageEvent<string>) => {
        const entry = toActivity(JSON.parse(event.data) as RunEventDTO)
        cursor = Math.max(cursor, entry.id)
        onEvent(entry)
      })
    }
    connect()
    return () => {
      window.clearTimeout(retry)
      source.close()
    }
  }
}

function activityQuery(after: number) {
  return new URLSearchParams({ cursor: String(after), defer_patch_inputs: 'true' })
}
