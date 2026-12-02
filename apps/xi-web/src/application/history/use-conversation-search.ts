import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { recentRunCount, type SessionSearchEntries } from '@/application/read-models'
import { historyQueries, queryKeys } from '@/application/queries'
import {
  mergeRunHistoryRecords,
  reconcileSearchEntries,
  restoreDeferredMessages,
  retainInstructionText,
} from '@/application/session-cache'
import type { Run } from '@/domain/run'
import { buildRunHistories, type HistoryRecord } from '@/domain/history'
import { archiveSearchFilter } from './search-characters'
import { searchSource } from './search-source'
import { archiveRead } from './archive-read'
import type { Match, SearchMessage } from './conversation-search'
import { useMessageBodies, useMessageCharacters } from './history-hooks'

const emptySource: ReturnType<typeof searchSource> = { messages: [], deferred: [] }

export function useConversationSearch(
  sessionId: string,
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  open: boolean,
  term: string,
  limit: number,
  hasUnloadedRuns: boolean,
  paged: boolean,
) {
  const api = useXiApi().history
  const client = useQueryClient()
  const needsArchive = open && term !== '' && (hasUnloadedRuns || runs.length > recentRunCount)
  const archive = useQuery(
    historyQueries.conversationSearch(
      api,
      sessionId,
      (entries) =>
        reconcileSearchEntries(
          entries,
          client.getQueryData<SessionSearchEntries>(queryKeys.conversationSearch(sessionId)),
        ),
      needsArchive,
      !paged || open,
    ),
  )
  const archiveReady = !needsArchive || archive.data !== undefined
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
    if (!open || !archiveReady) return emptySource
    if (!archive.data) return searchSource(runs, buildRunHistories(events))

    // Use the current runs and history, filling in text and older events from the index.
    const currentRuns = new Map(runs.map((run) => [run.id, run]))
    const indexedRuns = retainInstructionText(
      archive.data.runs
        .map((run) => {
          const current = currentRuns.get(run.id)
          currentRuns.delete(run.id)
          return current ?? run
        })
        .concat([...currentRuns.values()]),
      archive.data.runs,
    )
    const currentWithText = restoreDeferredMessages(events, archive.data.events)
    const indexedEvents = mergeRunHistoryRecords(currentWithText, archive.data.events)
    return searchSource(indexedRuns, buildRunHistories(indexedEvents))
  }, [open, archiveReady, archive.data, runs, events])
  const sameQuery = result?.query === term && result.source === messages
  const matches = sameQuery ? result.matches : []
  // Keep the previous page visible, but wait for the worker to fill the new page
  // before deciding that archived messages are needed.
  const current = archiveReady && sameQuery && result.limit === limit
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
  const failedRead = [needsArchive ? archive : undefined, characters, bodies].find(
    (read) => read?.isError,
  )
  useEffect(() => {
    if (!open) {
      if (paged)
        client.removeQueries({
          queryKey: queryKeys.conversationSearch(sessionId),
          type: 'inactive',
        })
      setResult(null)
      setFailed(false)
      return
    }
    const instance = new Worker(new URL('./conversation-search.worker.ts', import.meta.url), {
      type: 'module',
    })
    worker.current = instance
    instance.onerror = () => setFailed(true)
    return () => {
      instance.terminate()
      worker.current = null
    }
  }, [open, paged, client, sessionId])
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
    historyError: failedRead?.error?.message,
    retryHistory: () => void failedRead?.refetch(),
    reset,
  }
}
