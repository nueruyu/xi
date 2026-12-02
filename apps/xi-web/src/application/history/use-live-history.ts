import {
  historyQueries,
  queryKeys,
  readLiveCatchUpPage,
  sessionQueries,
} from '@/application/queries'
import { useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { GenerationPreview } from '@/domain/run'
import { useXiApi } from '@/application/api-context'
import {
  refreshRuns,
  releaseHistoryDetails,
  receiveLiveHistory,
  type CachedSession,
  reconcileInitialSnapshot,
} from '@/application/session-cache'
import type { SessionConnection } from '@/application/read-models'
import { catchUpHistory, runTransitions } from './live-sync'
import { subscribeToSessionHistory } from './session-event-stream'

const disconnectedSnapshotPollMs = 2000
const silentStreamRetryMs = 1500

export function useLiveHistory(id: string) {
  const { history, sessions, runs } = useXiApi()
  const client = useQueryClient()
  const [preview, setPreview] = useState<GenerationPreview | null>(null)
  const [streamAttempt, setStreamAttempt] = useState(0)
  const [connection, setConnection] = useState<SessionConnection>('connecting')
  // The frame already refreshes the lightweight session list. Observe its cache
  // so an external rename does not require another history download.
  const list = useQuery({
    ...sessionQueries.list(sessions),
    enabled: false,
    select: (sessions) => sessions.find((item) => item.id === id),
  })
  const summary = list.data
  const query = useQuery({
    refetchInterval:
      connection === 'disconnected' && summary?.lastEventId === undefined
        ? disconnectedSnapshotPollMs
        : false,
    ...historyQueries.initialSnapshot(history, id, (snapshot) =>
      reconcileInitialSnapshot(
        snapshot,
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
      ),
    ),
  })
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const key = queryKeys.sessionSnapshot(id)
    const after = client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0
    let alive = true
    let syncing = false
    let dirty = false
    async function sync() {
      syncing = true
      while (dirty && alive) {
        dirty = false
        await refreshRuns(runs, client, id)
      }
      syncing = false
    }
    const unsubscribe = subscribeToSessionHistory(
      history,
      id,
      after,
      (event) => {
        client.setQueryData<CachedSession>(
          key,
          (data) =>
            data && receiveLiveHistory(data, { events: [event], receivedThrough: event.id }),
        )
        if (runTransitions.has(event.kind)) {
          dirty = true
          if (!syncing) void sync()
        }
      },
      setConnection,
      setPreview,
    )
    return () => {
      alive = false
      unsubscribe()
      setPreview(null)
    }
  }, [client, history, runs, id, ready, streamAttempt])

  const serverCursor = summary?.lastEventId ?? 0
  const receivedCursor = query.data?.liveResumeCursor ?? 0
  useQuery({
    enabled: ready && connection === 'disconnected' && serverCursor > receivedCursor,
    ...historyQueries.catchUp(id, async (signal) => {
      const { after, cursor } = await catchUpHistory(client, id, serverCursor, signal, {
        readPage: (after) => readLiveCatchUpPage(history, id, after),
        refreshRuns: () => refreshRuns(runs, client, id),
      })
      if (cursor > after && !signal.aborted) setStreamAttempt((attempt) => attempt + 1)
      return cursor
    }),
  })
  // A proxy may also keep a dead stream open without reporting an error.
  useEffect(() => {
    if (!ready || connection === 'disconnected' || serverCursor <= receivedCursor) return
    const timer = window.setTimeout(
      () => setStreamAttempt((attempt) => attempt + 1),
      silentStreamRetryMs,
    )
    return () => window.clearTimeout(timer)
  }, [ready, connection, receivedCursor, serverCursor, list.dataUpdatedAt])
  const detail = query.data
  const previous = useRef<CachedSession>(undefined)
  useEffect(() => {
    if (detail?.conversationPage && previous.current?.session.id === id)
      releaseHistoryDetails(client, id, previous.current, detail)
    previous.current = detail
  }, [client, detail, id])
  useEffect(() => () => releaseHistoryDetails(client, id), [client, id])
  const data =
    detail && summary && detail.session.title !== summary.title
      ? { ...detail, session: { ...detail.session, title: summary.title } }
      : detail
  return { ...query, data, connection, preview }
}
