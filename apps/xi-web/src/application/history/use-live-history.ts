import { historyQueries, queryKeys, sessionQueries } from '@/application/queries'
import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { appendActivity } from '@/domain/history'
import {
  refreshRuns,
  useWorkbenchGateway,
  type CachedSession,
  type SessionConnection,
  type SessionDetail,
} from '@/application/workbench'
import { catchUpHistory, reconcileSnapshot, runTransitions } from './live-sync'

export function useLiveHistory(id: string) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  const [streamAttempt, setStreamAttempt] = useState(0)
  const [connection, setConnection] = useState<SessionConnection>('connecting')
  // The frame already refreshes the lightweight session list. Observe its cache
  // so an external rename does not require another transcript download.
  const list = useQuery({
    ...sessionQueries.list(gateway),
    enabled: false,
    select: (sessions) => sessions.find((item) => item.id === id),
  })
  const summary = list.data
  const query = useQuery({
    refetchInterval:
      connection === 'disconnected' && summary?.lastEventId === undefined ? 2000 : false,
    ...sessionQueries.detail(gateway, id, (snapshot) =>
      reconcileSnapshot(snapshot, client.getQueryData<CachedSession>(queryKeys.sessionDetail(id))),
    ),
  })
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const key = queryKeys.sessionDetail(id)
    const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
    let alive = true
    let syncing = false
    let dirty = false
    async function sync() {
      syncing = true
      while (dirty && alive) {
        dirty = false
        await refreshRuns(gateway, client, id)
      }
      syncing = false
    }
    const unsubscribe = gateway.subscribe(
      id,
      after,
      (event) => {
        client.setQueryData<SessionDetail>(key, (data) =>
          data ? { ...data, events: appendActivity(data.events, event) } : data,
        )
        if (runTransitions.has(event.kind)) {
          dirty = true
          if (!syncing) void sync()
        }
      },
      setConnection,
    )
    return () => {
      alive = false
      unsubscribe()
    }
  }, [client, gateway, id, ready, streamAttempt])

  const serverCursor = summary?.lastEventId ?? 0
  const receivedCursor = query.data?.events.at(-1)?.id ?? 0
  useQuery({
    enabled: ready && connection === 'disconnected' && serverCursor > receivedCursor,
    ...historyQueries.catchUp(id, async (signal) => {
      const { after, cursor } = await catchUpHistory(gateway, client, id, serverCursor, signal)
      if (cursor > after && !signal.aborted) setStreamAttempt((attempt) => attempt + 1)
      return cursor
    }),
  })
  // A proxy may also keep a dead stream open without reporting an error.
  useEffect(() => {
    if (!ready || connection === 'disconnected' || serverCursor <= receivedCursor) return
    const timer = window.setTimeout(() => setStreamAttempt((attempt) => attempt + 1), 1500)
    return () => window.clearTimeout(timer)
  }, [ready, connection, receivedCursor, serverCursor, list.dataUpdatedAt])
  const detail = query.data
  const data =
    detail && summary && detail.session.title !== summary.title
      ? { ...detail, session: { ...detail.session, title: summary.title } }
      : detail
  return { ...query, data, connection }
}
