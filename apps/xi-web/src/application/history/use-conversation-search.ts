import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useSessionHistoryGateway } from '@/application/gateway-context'
import { recentRunWindowSize } from '@/application/ports'
import { historyQueries, queryKeys } from '@/application/queries'
import {
  mergeArchivedActivity,
  reconcileSnapshot,
  type CachedSession,
} from '@/application/session-cache'
import type { Run } from '@/domain/run'
import { activityByRun, type Activity } from '@/domain/history'
import { archiveSearchFilter } from './search-characters'
import { searchSource } from './search-source'
import { archiveRead } from './archive-read'
import type { Match, SearchMessage } from './conversation-search'
import { useMessageBodies, useMessageCharacters } from './transcript-queries'

export function useConversationSearch(
  sessionId: string,
  runs: readonly Run[],
  events: readonly Activity[],
  open: boolean,
  term: string,
  limit: number,
) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  const needsArchive = open && Boolean(term) && runs.length > recentRunWindowSize
  const archive = useQuery({
    ...historyQueries.conversationSearch(gateway, sessionId, (snapshot) =>
      reconcileSnapshot(
        snapshot,
        client.getQueryData<CachedSession>(queryKeys.conversationSearch(sessionId)),
      ),
    ),
    enabled: needsArchive,
  })
  const worker = useRef<Worker | null>(null)
  const sequence = useRef(0)
  const [result, setResult] = useState<{
    source: SearchMessage[]
    query: string
    limit: number
    matches: Match[]
  } | null>(null)
  const [failed, setFailed] = useState(false)
  const { messages, deferred } = useMemo(() => {
    if (!open || (needsArchive && !archive.data)) return { messages: [], deferred: [] }
    const archivedRuns = new Map(archive.data?.runs.map((run) => [run.id, run]))
    const indexedRuns = runs.map((run) => {
      const archived = archivedRuns.get(run.id)
      return archived && (run.promptRef || run.followUps.some((item) => item.promptRef))
        ? archived
        : run
    })
    return searchSource(
      indexedRuns,
      activityByRun(mergeArchivedActivity(events, archive.data?.events ?? [])),
    )
  }, [open, needsArchive, archive.data, runs, events])
  const sameQuery = result?.query === term && result.source === messages
  const matches = sameQuery ? result.matches : []
  // Keep the previous page visible, but wait for the worker to fill the new page
  // before deciding that archived messages are needed.
  const current = sameQuery && result.limit === limit && (!needsArchive || !!archive.data)
  const filter = useMemo(() => archiveSearchFilter(term), [term])
  const candidates = useMemo(
    () => deferred.filter((entry) => filter.mayMatch(entry.characters)),
    [deferred, filter],
  )
  const { needsHistory, canChooseFirst, characterIds, bodyIds } = archiveRead({
    candidates,
    matches,
    limit,
    canScreen: filter.canScreen,
    ready: Boolean(open && term && current),
  })
  const characters = useMessageCharacters(sessionId, characterIds)
  const bodies = useMessageBodies(sessionId, bodyIds)
  const historyError =
    (needsArchive ? archive.error?.message : undefined) ??
    characters.error?.message ??
    bodies.error?.message
  const retryHistory = () =>
    void (needsArchive && archive.error
      ? archive.refetch()
      : characters.error
        ? characters.refetch()
        : bodies.refetch())
  useEffect(() => {
    if (!open) return
    const instance = new Worker(new URL('./conversation-search.worker.ts', import.meta.url), {
      type: 'module',
    })
    worker.current = instance
    instance.onerror = () => setFailed(true)
    return () => {
      instance.terminate()
      worker.current = null
    }
  }, [open])
  useEffect(() => {
    worker.current?.postMessage(messages)
  }, [messages])
  useEffect(() => {
    const instance = worker.current
    if (!instance || !term) return
    const request = ++sequence.current
    instance.onmessage = ({ data }: MessageEvent<{ request: number; matches: Match[] }>) => {
      if (data.request === request)
        setResult({ source: messages, query: term, limit, matches: data.matches })
    }
    instance.postMessage({ request, query: term, limit })
    return () => {
      instance.onmessage = null
    }
  }, [open, messages, term, limit])

  function reset() {
    setResult(null)
    setFailed(false)
  }
  return {
    matches,
    current,
    canChooseFirst,
    needsHistory,
    failed,
    historyError,
    retryHistory,
    reset,
  }
}
