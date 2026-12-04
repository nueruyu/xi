import {
  useCachedSessionSummary,
  useLiveHistoryCache,
  useLiveHistoryCatchUp,
  useLiveHistorySnapshot,
} from '@/application/queries'
import { useEffect, useRef, useState } from 'react'
import type { GenerationPreview } from '@/domain/run'
import { useXiApi } from '@/application/api-context'
import type { CachedSession } from '@/application/session-cache'
import type { SessionConnection } from '@/application/read-models'
import { subscribeToSessionHistory } from './session-event-stream'

const silentStreamRetryMs = 1500

export function useLiveHistory(id: string) {
  const history = useXiApi().history
  const cache = useLiveHistoryCache(id)
  const { release } = cache
  const [preview, setPreview] = useState<GenerationPreview | null>(null)
  const [openingRun, setOpeningRun] = useState<string | null>(null)
  const [streamAttempt, setStreamAttempt] = useState(0)
  const [connection, setConnection] = useState<SessionConnection>('connecting')
  // Observe the list so an external rename does not require another history download.
  const list = useCachedSessionSummary(id)
  const summary = list.data
  const query = useLiveHistorySnapshot(
    id,
    connection === 'disconnected' && summary?.lastEventId === undefined,
  )
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const after = cache.resumeCursor()
    let alive = true
    let syncing = false
    let dirty = false
    async function sync() {
      syncing = true
      while (dirty && alive) {
        dirty = false
        await cache.refresh()
      }
      syncing = false
    }
    const unsubscribe = subscribeToSessionHistory(history, id, after, {
      onEvent: (event) => {
        if (cache.receive(event)) {
          dirty = true
          if (!syncing) void sync()
        }
      },
      onConnection: setConnection,
      onPreview: setPreview,
      onWorkspaceOpening: setOpeningRun,
    })
    return () => {
      alive = false
      unsubscribe()
      setPreview(null)
      setOpeningRun(null)
    }
  }, [cache, history, id, ready, streamAttempt])

  const serverCursor = summary?.lastEventId ?? 0
  const receivedCursor = query.data?.liveResumeCursor ?? 0
  useLiveHistoryCatchUp(
    id,
    ready && connection === 'disconnected' && serverCursor > receivedCursor,
    async (signal) => {
      const { after, cursor } = await cache.catchUp(serverCursor, signal)
      if (cursor > after && !signal.aborted) setStreamAttempt((attempt) => attempt + 1)
      return cursor
    },
  )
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
      release(previous.current, detail)
    previous.current = detail
  }, [release, detail, id])
  useEffect(() => () => release(), [release])
  const data =
    detail && summary && detail.session.title !== summary.title
      ? { ...detail, session: { ...detail.session, title: summary.title } }
      : detail
  return { ...query, data, connection, preview, openingRun }
}
