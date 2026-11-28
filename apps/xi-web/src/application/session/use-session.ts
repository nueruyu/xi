import { useEffect, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { appendActivity, retainLoadedTools } from './activity'
import type { SessionConnection, SessionDetail } from './gateway'
import { useGateway } from './provider'
import { detailKey, listKey, refreshRuns, type CachedSession } from './session-cache'
import { retainInstructionText } from './message-text'

const runTransitions = new Set([
  'queued',
  'started',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
  'follow_up_accepted',
  'follow_up_delivered',
])

export function useSession(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  const [streamAttempt, setStreamAttempt] = useState(0)
  const [connection, setConnection] = useState<SessionConnection>('connecting')
  // The frame already refreshes the lightweight session list. Observe its cache
  // so an external rename does not require another transcript download.
  const list = useQuery({
    queryKey: listKey,
    queryFn: () => gateway.listSessions(),
    enabled: false,
    select: (sessions) => sessions.find((item) => item.id === id),
  })
  const summary = list.data
  const query = useQuery({
    queryKey: detailKey(id),
    refetchInterval:
      connection === 'disconnected' && summary?.lastEventId === undefined ? 2000 : false,
    queryFn: async () => {
      const snapshot = await gateway.getSession(id)
      const current = client.getQueryData<CachedSession>(detailKey(id))
      const cursor = snapshot.events.at(-1)?.id ?? 0
      const events = snapshot.events.slice()
      if (current && events.some((event) => event.textDeferred)) {
        const loaded = new Map(
          current.events
            .filter(
              (e) =>
                (!e.textDeferred || e.searchCharacters !== undefined) &&
                (e.kind === 'text' || e.kind === 'completed'),
            )
            .map((e) => [e.id, e]),
        )
        for (let i = 0; i < events.length; i++) {
          if (events[i].textDeferred) events[i] = loaded.get(events[i].id) ?? events[i]
        }
      }
      const pending = current?.events.filter((event) => event.id > cursor) ?? []
      const newerRuns = current?.runsCursor !== undefined && current.runsCursor > cursor
      return {
        ...snapshot,
        runs: newerRuns
          ? current.runs
          : current
            ? retainInstructionText(snapshot.runs, current.runs)
            : snapshot.runs,
        runsCursor: newerRuns ? current.runsCursor : cursor,
        events: pending.reduce(
          appendActivity,
          current ? retainLoadedTools(events, current.events) : events,
        ),
      }
    },
  })
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const key = detailKey(id)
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
    queryKey: ['session-catch-up', id],
    enabled: ready && connection === 'disconnected' && serverCursor > receivedCursor,
    refetchInterval: 2000,
    queryFn: async ({ signal }) => {
      const key = detailKey(id)
      const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
      let cursor = after
      let refresh = false
      try {
        while (!signal.aborted && cursor < serverCursor) {
          const page = await gateway.getActivityPage(id, cursor)
          if (signal.aborted) break
          if (page === null) {
            await client.invalidateQueries({ queryKey: key })
            break
          }
          const next = page.at(-1)?.id ?? cursor
          if (next <= cursor) break
          cursor = next
          refresh ||= page.some((event) => runTransitions.has(event.kind))
          client.setQueryData<SessionDetail>(
            key,
            (data) =>
              data && {
                ...data,
                events: page.reduce(appendActivity, data.events),
              },
          )
        }
      } finally {
        if (refresh && !signal.aborted) await refreshRuns(gateway, client, id)
      }
      if (cursor > after && !signal.aborted) setStreamAttempt((attempt) => attempt + 1)
      return cursor
    },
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
