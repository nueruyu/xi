import type { ApiSchemas } from '@xi/api-client'
import {
  reconcileInitialSnapshot,
  receiveLiveHistory,
  type CachedSession,
} from '@/application/session-cache'
import { QueryClient } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import { catchUpHistory, historyQueries, queryKeys, refreshRuns } from '@/application/queries'
import type { InitialConversationSnapshot } from '@/application/read-models'
import { activity, run, session } from '../../../session-fixtures'

function wireEvent(event: ReturnType<typeof activity>): ApiSchemas['SessionTimelineEntryDTO'] {
  return {
    id: event.id,
    kind: event.kind,
    run_id: event.runId,
    text: event.text,
    detail: event.detail,
    repository: event.repository,
  }
}

function wireRun({ id, status, prompt, createdAt }: ReturnType<typeof run>): ApiSchemas['RunDTO'] {
  return { id, status, prompt, created_at: createdAt, follow_ups: [] }
}

const key = queryKeys.sessionSnapshot(session.id)
const initial: InitialConversationSnapshot = {
  session,
  runs: [],
  events: [activity(1, 'started')],
  liveResumeCursor: 1,
  coveredRunIds: [],
  toolHistorySummaries: [],
}
function seededClient() {
  const client = new QueryClient()
  client.setQueryData(key, reconcileInitialSnapshot(initial))
  return client
}

it('continues from the cached event and refreshes changed runs once after all pages', async () => {
  const client = seededClient()
  const read = vi
    .fn()
    .mockResolvedValueOnce({ events: [activity(2, 'stopping')], receivedThrough: 2 })
    .mockResolvedValueOnce({ events: [activity(4, 'stopped')], receivedThrough: 4 })
  const refresh = vi.fn(async () => {})
  await expect(
    catchUpHistory(client, session.id, 4, new AbortController().signal, {
      readPage: read,
      refreshRuns: refresh,
    }),
  ).resolves.toEqual({ after: 1, cursor: 4 })
  expect(read.mock.calls).toEqual([[1], [2]])
  expect(client.getQueryData<CachedSession>(key)?.events.map((e) => e.id)).toEqual([1, 2, 4])
  expect(refresh).toHaveBeenCalledTimes(1)
})

it('invalidates a missing history cursor, and ignores a page after cancellation', async () => {
  const client = seededClient()
  const refresh = vi.fn(async () => {})
  const abort = new AbortController()
  await catchUpHistory(client, session.id, 2, abort.signal, {
    readPage: async () => {
      abort.abort()
      return { events: [activity(2, 'stopped')], receivedThrough: 2 }
    },
    refreshRuns: refresh,
  })
  expect(client.getQueryData<CachedSession>(key)?.events).toHaveLength(1)
  await catchUpHistory(client, session.id, 2, new AbortController().signal, {
    readPage: async () => null,
    refreshRuns: refresh,
  })
  expect(client.getQueryState(key)?.isInvalidated).toBe(true)
  expect(refresh).not.toHaveBeenCalled()
})

it('restarts an incomplete tool read and caches only the complete transcript', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const call = activity(2, 'tool_call'),
    result = activity(5, 'tool_result')
  const summary = { runId: 'r', throughEventId: 5, eventCount: 2 }
  const read = vi
    .fn()
    .mockResolvedValueOnce({ events: [wireEvent(call)] })
    .mockRejectedValueOnce(new Error('Try again'))
    .mockResolvedValueOnce({ events: [wireEvent(call)] })
    .mockResolvedValueOnce({ events: [wireEvent(result)] })
  const options = historyQueries.tools({ getToolActivity: read }, session.id, summary)
  await expect(client.fetchQuery(options)).rejects.toThrow('Try again')
  expect(client.getQueryData(options.queryKey)).toBeUndefined()
  await expect(client.fetchQuery(options)).resolves.toEqual([call, result])
  await expect(client.fetchQuery(options)).resolves.toEqual([call, result])
  expect(read.mock.calls).toEqual(
    [0, 2, 0, 2].map((cursor) => [session.id, 'r', { cursor, through: 5 }]),
  )
})

it('uses the cache at snapshot completion even when an intervening run delta already settled', async () => {
  const client = seededClient()
  const snapshot = {
    ...initial,
    runs: [run('earlier', 'completed'), run('r', 'queued')],
    conversationPage: { firstRunNumber: 1, totalRuns: 2, queuedCount: 1 },
    coveredRunIds: ['earlier', 'r'],
  }
  client.setQueryData(key, reconcileInitialSnapshot(snapshot))
  let release!: (snapshot: ApiSchemas['GetConversationResponse']) => void
  const pending = new Promise<ApiSchemas['GetConversationResponse']>((resolve) => {
    release = resolve
  })
  const fetching = client.fetchQuery(
    historyQueries.initialSnapshot({ getConversation: () => pending }, session.id, (s) =>
      reconcileInitialSnapshot(s, client.getQueryData<CachedSession>(key)),
    ),
  )
  client.setQueryData<CachedSession>(
    key,
    (cache) =>
      cache &&
      receiveLiveHistory(cache, { events: [activity(2, 'cancelled')], receivedThrough: 2 }),
  )
  const listSessionRuns = vi.fn(async () => ({
    partial: true,
    runs: [wireRun(run('r', 'cancelled'))],
  }))
  await refreshRuns({ listSessionRuns }, client, session.id)
  expect(listSessionRuns).toHaveBeenCalledWith(session.id, { after: 1 })
  release({
    session: {
      id: session.id,
      title: session.title,
      deleting: session.deleting,
      repositories: [...session.repositories],
      environment_id: session.environmentId,
      environment_name: session.environmentName,
      created_at: session.createdAt,
    },
    runs: snapshot.runs.map(wireRun),
    events: snapshot.events.map(wireEvent),
    conversation_start: { covered_run_ids: ['earlier', 'r'], live_resume_cursor: 1 },
    conversation_page: {
      first_run_number: 1,
      total_runs: 2,
      active_run_id: null,
      active_status: null,
      queued_runs: 1,
    },
  })
  const result = await fetching
  expect(result.runs.map((r) => r.status)).toEqual(['completed', 'cancelled'])
  expect(result.events.at(-1)?.kind).toBe('cancelled')
  expect(result.runUpdateCursor).toBe(2)
})
