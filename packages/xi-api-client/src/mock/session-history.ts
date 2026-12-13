import type {
  ApiSchemas,
  GetRunPageQuery,
  GetRunEventPageQuery,
  ListActivityQuery,
  MessageBodiesQuery,
  MessageCharactersQuery,
  SessionHistoryApi,
  StreamEventsQuery,
  ToolActivityQuery,
} from '../api.js'
import { HttpError } from '../http.js'
import type { SessionEventHandlers } from '../session-event-stream.js'
import { eventDto, runDto, sessionDto, sessionUsageDto, type StoredRun } from './models.js'
import { mockRunPage, runPromptRef } from './run-page.js'
import type { MockSessionStore } from './store.js'

const activityPageSize = 100

function runWithoutUsage(run: StoredRun) {
  const dto = runDto({ ...run, usage: undefined })
  delete dto.usage
  delete dto.metrics
  return dto
}

function runPreview(run: StoredRun) {
  return {
    ...runWithoutUsage(run),
    prompt: [...run.prompt.trim().split(/\s+/).join(' ')].slice(0, 160).join(''),
    follow_ups: [],
  }
}

export class MockSessionHistoryApi implements SessionHistoryApi {
  constructor(private readonly store: MockSessionStore) {}

  async getSession(id: string): Promise<ApiSchemas['GetSessionResponse']> {
    const { session, runs, events, sessionUsage, summary } = this.store.get(id)
    return {
      session: sessionDto(session, summary),
      summary,
      runs: runs.map(runDto),
      events: events.map(eventDto),
      session_usage: sessionUsageDto(sessionUsage),
    }
  }

  async getRunPage(id: string, query?: GetRunPageQuery) {
    return mockRunPage(this.store.get(id), query?.run_page ?? 'latest', query?.run_anchor)
  }

  async getSearchableMessages(id: string): Promise<ApiSchemas['SearchableMessagesResponse']> {
    const { runs, events } = this.store.get(id)
    return {
      runs: runs.map(runWithoutUsage),
      events: events
        .filter((event) => ['text', 'completed', 'follow_up_accepted'].includes(event.kind))
        .map(eventDto),
    }
  }

  async getSessionChanges(id: string): Promise<ApiSchemas['SessionChangesResponse']> {
    const { runs, events } = this.store.get(id)
    return {
      runs: runs.map(runPreview),
      events: events
        .filter((event) => /^(run_)?diff/.test(event.kind))
        .map((event) => {
          const dto = eventDto(event)
          if (event.kind === 'diff' || event.kind === 'run_diff') {
            dto.text = ''
            dto.detail ??= 'deferred'
          }
          return dto
        }),
    }
  }

  async getRunList(id: string): Promise<ApiSchemas['RunListResponse']> {
    const { session, runs, summary } = this.store.get(id)
    return { session: sessionDto(session, summary), summary, runs: runs.map(runPreview) }
  }

  async getRunEventPage(
    id: string,
    query?: GetRunEventPageQuery,
  ): Promise<ApiSchemas['GetRunEventPageResponse']> {
    const { runs, events } = this.store.get(id)
    const runId = query?.run_id ?? runs.at(-1)?.id
    const after = query?.cursor ?? 0
    const history = events.filter((event) => event.runId === runId && event.id > after)
    const pageSize = query?.page_size ?? 64
    return {
      runs: runs.filter((run) => run.id === runId).map(runPreview),
      events: history.slice(0, pageSize).map(eventDto),
      history_through: history.length > pageSize ? history.at(-1)?.id : null,
    }
  }

  async listActivity(id: string, query?: ListActivityQuery) {
    const after = query?.cursor ?? 0
    const events = this.store
      .get(id)
      .events.filter(
        (event) =>
          event.id > after &&
          (query?.model_request_id == null ||
            (event.modelRequestId === query.model_request_id &&
              ['inference_started', 'inference_finished'].includes(event.kind))),
      )
      .slice(0, activityPageSize)
      .map(eventDto)
    return { events }
  }

  async getToolActivity(id: string, runId: string, query: ToolActivityQuery) {
    const events = this.store
      .get(id)
      .events.filter(
        (event) =>
          event.runId === runId &&
          event.kind.startsWith('tool_') &&
          event.kind !== 'tool_history' &&
          event.id > (query.cursor ?? 0) &&
          event.id <= query.through,
      )
      .slice(0, activityPageSize)
      .map(eventDto)
    return { events }
  }

  async getMessageCharacters(id: string, { ids }: MessageCharactersQuery) {
    this.store.get(id)
    return Object.fromEntries(ids.map((id) => [id, null]))
  }

  async getMessageBodies(id: string, { ids }: MessageBodiesQuery) {
    return Object.fromEntries(
      this.store
        .get(id)
        .events.filter((event) => ids.includes(event.id))
        .map((event) => [event.id, event.text]),
    )
  }

  async getInstructionText(
    id: string,
    { ids, characters_only }: ApiSchemas['InstructionTextRequest'],
  ) {
    const { runs } = this.store.get(id)
    const values: Record<string, string | null> = Object.create(null)
    for (const run of runs) {
      const ref = runPromptRef(run)
      if (ids.includes(ref)) values[ref] = characters_only ? null : run.prompt
      for (const input of run.followUps) {
        const ref = input.promptRef ?? input.id
        if (ids.includes(ref)) values[ref] = characters_only ? null : input.prompt
      }
    }
    return values
  }

  async getEvent(id: string, eventId: number) {
    const event = this.store.get(id).events.find((item) => item.id === eventId)
    if (!event) throw new HttpError(404, 'Event not found.')
    return eventDto(event)
  }

  async getToolExecution(
    id: string,
    executionId: string,
  ): Promise<ApiSchemas['ToolExecutionResponse']> {
    const { events } = this.store.get(id)
    const launch = events.find(
      (event) => event.kind === 'tool_call' && String(event.id) === executionId && event.toolCallId,
    )
    if (!launch?.toolCallId) throw new HttpError(404, 'Tool execution not found.')
    const related = events.filter(
      (event) => event.runId === launch.runId && event.toolCallId === launch.toolCallId,
    )
    const outcomes = {
      tool_result: 'completed',
      tool_error: 'failed',
      tool_cancelled: 'cancelled',
      tool_interrupted: 'interrupted',
    } as const
    const terminal = related.filter((event) => Object.hasOwn(outcomes, event.kind)).at(-1)
    return {
      id: executionId,
      run_id: launch.runId,
      call_id: launch.toolCallId,
      name: launch.text,
      arguments: launch.detail,
      state: terminal
        ? outcomes[terminal.kind as keyof typeof outcomes]
        : related.some((event) => event.kind === 'tool_started')
          ? 'running'
          : 'queued',
      result: terminal?.detail ?? null,
      summary: null,
    }
  }

  async getPatch(id: string, eventId: number) {
    const event = this.store
      .get(id)
      .events.find(
        (item) =>
          item.id === eventId &&
          (item.kind === 'diff' || item.kind === 'run_diff') &&
          item.detail === null,
      )
    if (!event) throw new HttpError(404, 'Patch not found.')
    return event.text
  }

  streamEvents(id: string, query: StreamEventsQuery, handlers: SessionEventHandlers) {
    const after = query?.cursor ?? 0
    const through = query?.through
    if (through != null) {
      handlers.onOpen?.()
      for (const event of this.store.get(id).events) {
        if (
          event.id > after &&
          event.id <= through &&
          (!query?.run_id || query.run_id === event.runId)
        )
          handlers.onActivity(eventDto(event))
      }
      handlers.onReplayEnd?.(through)
      return () => {}
    }
    return this.store.subscribe(
      id,
      after,
      (event) => {
        if (!query?.run_id || query.run_id === event.runId) handlers.onActivity(eventDto(event))
      },
      handlers.onOpen,
      (runId) => {
        if (!query?.run_id || query.run_id === runId) handlers.onSummaryUpdated?.(runId)
      },
    )
  }
}
