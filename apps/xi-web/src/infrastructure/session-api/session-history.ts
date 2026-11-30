import {
  type MessageTextPart,
  type SessionSnapshot,
  type SessionConnection,
  recentRunWindowSize,
  type SessionHistoryGateway,
} from '@/application/ports'
import type { GenerationPreview } from '@/domain/run'
import type { Activity, MessageRef } from '@/domain/history'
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

export class HttpSessionHistoryGateway implements SessionHistoryGateway {
  async getSnapshot(
    id: string,
    detail: 'compact' | 'full' | 'search' = 'compact',
  ): Promise<SessionSnapshot> {
    const query =
      detail === 'full'
        ? ''
        : `?compact=true&defer_patch_inputs=true&message_window=${recentRunWindowSize}&defer_old_tools=true&defer_old_instructions=true${detail === 'compact' ? '&limit_activity=true' : ''}`
    const data = await request<{
      session: SessionDTO
      runs: RunDTO[]
      session_usage?: SessionUsageDTO
      events: RunEventDTO[]
    }>(sessionPath(id) + query)
    return {
      session: toSession(data.session),
      sessionUsage: toSessionUsage(data.session_usage),
      runs: data.runs.map(toRun),
      events: data.events.map(toActivity),
    }
  }

  async getActivityPage(id: string, after: number, runIds?: readonly string[]) {
    const params = new URLSearchParams({ cursor: String(after), defer_patch_inputs: 'true' })
    for (const runId of runIds ?? []) params.append('run_ids', runId)
    try {
      const data = await request<{ events: RunEventDTO[] }>(`${sessionPath(id)}/activity?${params}`)
      return data.events.map(toActivity)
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
