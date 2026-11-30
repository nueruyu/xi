import {
  refreshRuns,
  reconcileSnapshot,
  receiveActivity,
  type CachedSession,
} from '@/application/session-cache'
import { QueryClient } from '@tanstack/react-query'
import { expect, it, vi } from 'vitest'
import { catchUpHistory } from '@/application/history/live-sync'
import { historyQueries, queryKeys } from '@/application/queries'
import { loadToolHistory } from '@/application/history/load-tool-history'
import type { SessionSnapshot } from '@/application/ports'
import { activity, run, session } from '../../../session-fixtures'

const key = queryKeys.sessionSnapshot(session.id)
function seededClient() {
  const client = new QueryClient()
  client.setQueryData<SessionSnapshot>(key, { session, runs: [], events: [activity(1, 'started')] })
  return client
}

it('continues from the cached event and refreshes changed runs once after all pages', async () => {
  const client = seededClient()
  const read = vi
    .fn()
    .mockResolvedValueOnce([activity(2, 'stopping')])
    .mockResolvedValueOnce([activity(4, 'stopped')])
  const refresh = vi.fn(async () => {})
  await expect(
    catchUpHistory(client, session.id, 4, new AbortController().signal, {
      readPage: read,
      refreshRuns: refresh,
    }),
  ).resolves.toEqual({ after: 1, cursor: 4 })
  expect(read.mock.calls).toEqual([[1], [2]])
  expect(client.getQueryData<SessionSnapshot>(key)?.events.map((e) => e.id)).toEqual([1, 2, 4])
  expect(refresh).toHaveBeenCalledTimes(1)
})

it('invalidates a missing history cursor, and ignores a page after cancellation', async () => {
  const client = seededClient()
  const refresh = vi.fn(async () => {})
  const abort = new AbortController()
  await catchUpHistory(client, session.id, 2, abort.signal, {
    readPage: async () => {
      abort.abort()
      return [activity(2, 'stopped')]
    },
    refreshRuns: refresh,
  })
  expect(client.getQueryData<SessionSnapshot>(key)?.events).toHaveLength(1)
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
  const marker = { ...activity(5, 'tool_history'), text: '2' }
  const read = vi
    .fn()
    .mockResolvedValueOnce([call])
    .mockRejectedValueOnce(new Error('Try again'))
    .mockResolvedValueOnce([call])
    .mockResolvedValueOnce([result])
  const options = historyQueries.tools(session.id, marker, () => loadToolHistory(marker, read))
  await expect(client.fetchQuery(options)).rejects.toThrow('Try again')
  expect(client.getQueryData(options.queryKey)).toBeUndefined()
  await expect(client.fetchQuery(options)).resolves.toEqual([call, result])
  await expect(client.fetchQuery(options)).resolves.toEqual([call, result])
  expect(read.mock.calls).toEqual([[0], [2], [0], [2]])
})

it('uses the cache at snapshot completion even when an intervening run delta already settled', async () => {
  const client = seededClient()
  const snapshot = {
    ...client.getQueryData<SessionSnapshot>(key)!,
    runs: [run('earlier', 'completed'), run('r', 'queued')],
  }
  client.setQueryData(key, reconcileSnapshot(snapshot))
  let release!: (snapshot: SessionSnapshot) => void
  const pending = new Promise<SessionSnapshot>((resolve) => {
    release = resolve
  })
  const fetching = client.fetchQuery(
    historyQueries.snapshot({ getSnapshot: () => pending }, session.id, (s) =>
      reconcileSnapshot(s, client.getQueryData<CachedSession>(key)),
    ),
  )
  client.setQueryData<CachedSession>(
    key,
    (cache) => cache && receiveActivity(cache, [activity(2, 'cancelled')]),
  )
  const getSessionRuns = vi.fn(async () => ({ partial: true, runs: [run('r', 'cancelled')] }))
  await refreshRuns({ getSessionRuns }, client, session.id)
  expect(getSessionRuns).toHaveBeenCalledWith(session.id, 1)
  release(snapshot)
  const result = await fetching
  expect(result.runs.map((r) => r.status)).toEqual(['completed', 'cancelled'])
  expect(result.events.at(-1)?.kind).toBe('cancelled')
  expect(result.runsCursor).toBe(2)
})
