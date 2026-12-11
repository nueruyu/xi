import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { useXiApi } from '@/application/api-context'
import { queryKeys } from './keys'
import { historyQueries } from './history'
import { readLiveCatchUpPage } from './history-reads'
import { refreshRuns } from './run'
import { releaseHistoryDetails } from './release-history-details'

import {
  receiveLiveHistory,
  receiveGenerationPreview,
  reconcileInitialSnapshot,
  type CachedSession,
} from '@/application/session-cache'
import type { LiveHistoryBatch } from '@/application/read-models'
import type { HistoryRecord } from '@/domain/history'
import type { GenerationPreview } from '@/domain/run'

const disconnectedSnapshotPollMs = 2000

const runTransitions = new Set([
  'queued',
  'started',
  'usage_updated',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
  'follow_up_accepted',
  'follow_up_delivered',
])

export async function catchUpHistory(
  client: QueryClient,
  id: string,
  serverCursor: number,
  signal: AbortSignal,
  {
    readPage,
    refreshRuns,
  }: {
    readPage: (after: number) => Promise<LiveHistoryBatch | null>
    refreshRuns: () => Promise<void>
  },
) {
  const key = queryKeys.sessionSnapshot(id)
  const after = client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0
  let cursor = after
  let runsChanged = false
  try {
    while (!signal.aborted && cursor < serverCursor) {
      const page = await readPage(cursor)
      if (signal.aborted) break
      if (page === null) {
        await client.invalidateQueries({ queryKey: key })
        break
      }
      const next = page.receivedThrough
      if (next <= cursor) break
      cursor = next
      runsChanged ||= page.events.some((event) => runTransitions.has(event.kind))
      client.setQueryData<CachedSession>(key, (data) => data && receiveLiveHistory(data, page))
    }
  } finally {
    if (runsChanged && !signal.aborted) await refreshRuns()
  }
  return { after, cursor }
}

export function useLiveHistorySnapshot(id: string, pollWhileDisconnected: boolean) {
  const history = useXiApi().history
  const client = useQueryClient()
  return useQuery({
    ...historyQueries.initialSnapshot(history, id, (snapshot) =>
      reconcileInitialSnapshot(
        snapshot,
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
      ),
    ),
    refetchInterval: pollWhileDisconnected ? disconnectedSnapshotPollMs : false,
  })
}

export function useLiveHistoryCache(id: string) {
  const { history, runs } = useXiApi()
  const client = useQueryClient()
  const release = useCallback(
    (previous?: CachedSession, next?: CachedSession) =>
      releaseHistoryDetails(client, id, previous, next),
    [client, id],
  )
  return useMemo(() => {
    const key = queryKeys.sessionSnapshot(id)
    const refresh = () => refreshRuns(runs, client, id)
    return {
      resumeCursor: () => client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0,
      setPreview(preview: GenerationPreview | null) {
        client.setQueryData<CachedSession>(
          key,
          (data) => data && receiveGenerationPreview(data, preview),
        )
      },
      receive(event: HistoryRecord) {
        client.setQueryData<CachedSession>(
          key,
          (data) =>
            data && receiveLiveHistory(data, { events: [event], receivedThrough: event.id }),
        )
        return runTransitions.has(event.kind)
      },
      refresh,
      catchUp: (serverCursor: number, signal: AbortSignal) =>
        catchUpHistory(client, id, serverCursor, signal, {
          readPage: (after) => readLiveCatchUpPage(history, id, after),
          refreshRuns: refresh,
        }),
      release,
    }
  }, [client, history, id, release, runs])
}

export function useLiveHistoryCatchUp(
  id: string,
  enabled: boolean,
  load: (signal: AbortSignal) => Promise<number>,
) {
  return useQuery({ ...historyQueries.catchUp(id, load), enabled })
}
