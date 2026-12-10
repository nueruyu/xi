import type { ApiSchemas, GetConversationQuery } from '../api.js'
import { HttpError } from '../http.js'
import {
  eventDto,
  runDto,
  sessionDto,
  sessionUsageDto,
  type StoredRun,
  type StoredSnapshot,
} from './models.js'

const encoder = new TextEncoder()
const maxRuns = 50
const pageBudget = 256 * 1024

function long(value: string) {
  return encoder.encode(value).byteLength > 1024
}

export function runPromptRef(run: StoredRun) {
  return run.promptRef ?? 'run:' + run.id
}

function compactRun(run: StoredRun): ApiSchemas['RunDTO'] {
  const dto = runDto(run)
  return {
    ...dto,
    ...(long(dto.prompt)
      ? { prompt: [...dto.prompt].slice(0, 160).join(''), prompt_ref: runPromptRef(run) }
      : {}),
    follow_ups: dto.follow_ups.map((input) =>
      long(input.prompt)
        ? {
            ...input,
            prompt: [...input.prompt].slice(0, 160).join(''),
            prompt_ref: input.prompt_ref ?? input.id,
          }
        : input,
    ),
  }
}

function workspaceChange(kind: string) {
  return kind === 'diff' || kind === 'diff_summary' || kind === 'diff_unavailable'
}

export function mockConversationPage(
  snapshot: StoredSnapshot,
  direction: NonNullable<NonNullable<GetConversationQuery>['run_page']>,
  anchor?: string | null,
): ApiSchemas['GetConversationResponse'] {
  const { session, runs, events, sessionUsage, summary } = snapshot
  const index = anchor ? runs.findIndex((run) => run.id === anchor) : -1
  if (direction !== 'latest' && index < 0) throw new HttpError(404, 'Run not found.')
  const firstCandidate = direction === 'at' ? index : direction === 'after' ? index + 1 : 0
  const endCandidate = direction === 'before' ? index : runs.length
  const backwards = direction === 'latest' || direction === 'before'
  const pageRuns: ApiSchemas['RunDTO'][] = []
  const pageEvents: ApiSchemas['SessionTimelineEntryDTO'][] = []
  const byRun = new Map<string, ApiSchemas['SessionTimelineEntryDTO'][]>()
  const workspace = new Map<string | null, ApiSchemas['SessionTimelineEntryDTO']>()
  for (const event of events) {
    const dto = eventDto(event)
    if ((event.kind === 'completed' || event.kind === 'text') && long(event.text)) {
      dto.text = ''
      dto.text_deferred = true
    }
    if (event.kind === 'diff' || event.kind === 'run_diff') {
      dto.text = ''
      dto.detail ??= 'deferred'
    }
    if (workspaceChange(event.kind)) workspace.set(event.repository, dto)
    const items = byRun.get(event.runId)
    if (items) items.push(dto)
    else byRun.set(event.runId, [dto])
  }
  let bytes = 0
  let firstRunNumber = firstCandidate + 1
  for (
    let i = backwards ? endCandidate - 1 : firstCandidate;
    i >= firstCandidate && i < endCandidate && pageRuns.length < maxRuns;
    i += backwards ? -1 : 1
  ) {
    const run = compactRun(runs[i])
    const records = byRun.get(run.id) ?? []
    const size = encoder.encode(JSON.stringify([run, records])).byteLength
    if (pageRuns.length && bytes + size > pageBudget) break
    if (backwards) pageRuns.unshift(run)
    else pageRuns.push(run)
    for (const record of records) pageEvents.push(record)
    firstRunNumber = Math.min(i + 1, pageRuns.length === 1 ? i + 1 : firstRunNumber)
    bytes += size
  }
  if (direction === 'latest') {
    const ids = new Set(pageEvents.map((record) => record.id))
    pageEvents.push(...[...workspace.values()].filter((record) => !ids.has(record.id)))
  }
  const current =
    direction === 'latest'
      ? runs.find((run) => run.status === 'running' || run.status === 'stopping')
      : undefined
  return {
    session: sessionDto(session, summary),
    summary,
    runs: pageRuns,
    events: pageEvents.sort((a, b) => a.id - b.id),
    session_usage: direction === 'latest' ? sessionUsageDto(sessionUsage) : undefined,
    conversation_start: {
      covered_run_ids: pageRuns.map((run) => run.id),
      live_resume_cursor: direction === 'latest' ? (events.at(-1)?.id ?? 0) : 0,
    },
    conversation_page: {
      first_run_number: firstRunNumber,
      total_runs: runs.length,
      active_run_id: current?.id ?? null,
      active_status:
        current?.status === 'running' || current?.status === 'stopping' ? current.status : null,
      queued_runs: runs.filter((run) => run.status === 'queued').length,
    },
  }
}
