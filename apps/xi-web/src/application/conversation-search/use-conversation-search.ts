import { useEffect, useMemo, useRef, useState } from 'react'
import { recentRunCount } from '@/application/read-models'
import {
  useConversationArchive,
  useDiscardConversationArchive,
  useMessageBodies,
  useMessageCharacters,
} from '@/application/queries'
import type { Run } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import { archiveSearchFilter } from './search-characters'
import { conversationSearchSource } from './search-source'
import { useConversationSearchWorker, type ConversationSearchWorker } from './worker-context'
import { archiveRead } from './archive-read'
import type { Match, SearchMessage } from './conversation-search'

const emptySource: ReturnType<typeof conversationSearchSource> = { messages: [], deferred: [] }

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
  const needsArchive = open && term !== '' && (hasUnloadedRuns || runs.length > recentRunCount)
  const archive = useConversationArchive(sessionId, needsArchive, !paged || open)
  const discardArchive = useDiscardConversationArchive(sessionId)
  const archiveReady = !needsArchive || archive.data !== undefined
  const createWorker = useConversationSearchWorker()
  const worker = useRef<ConversationSearchWorker | null>(null)
  const [result, setResult] = useState<{
    source: SearchMessage[]
    query: string
    limit: number
    matches: Match[]
  } | null>(null)
  const [failed, setFailed] = useState(false)
  const { messages, deferred } = useMemo(
    () =>
      open && archiveReady ? conversationSearchSource(runs, events, archive.data) : emptySource,
    [open, archiveReady, archive.data, runs, events],
  )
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
      if (paged) discardArchive()
      setResult(null)
      setFailed(false)
      return
    }
    const instance = createWorker(() => setFailed(true))
    worker.current = instance
    return () => {
      instance.close()
      worker.current = null
    }
  }, [open, paged, discardArchive, createWorker])
  useEffect(() => {
    worker.current?.setMessages(messages)
  }, [messages])
  useEffect(() => {
    if (!term) return
    return worker.current?.search(term, limit, (matches) =>
      setResult({ source: messages, query: term, limit, matches }),
    )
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
