import { useEffect, useMemo, useRef, useState } from 'react'
import { recentRunCount } from '@/application/read-models'
import {
  useConversationSearchIndex,
  useDiscardConversationSearchIndex,
  useMessageBodies,
  useMessageCharacters,
} from '@/application/queries'
import type { Run } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import { createCharacterFilter } from './character-filter'
import { buildSearchSource } from './search-source'
import { useCreateConversationSearcher, type ConversationSearcher } from './searcher-context'
import { planDeferredReads } from './deferred-read-plan'
import type { MessageMatch, SearchableMessage } from './conversation-search'

const emptySource: ReturnType<typeof buildSearchSource> = { messages: [], deferred: [] }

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
  const needsSearchIndex = open && term !== '' && (hasUnloadedRuns || runs.length > recentRunCount)
  const searchIndex = useConversationSearchIndex(sessionId, needsSearchIndex, !paged || open)
  const discardSearchIndex = useDiscardConversationSearchIndex(sessionId)
  const indexReady = !needsSearchIndex || searchIndex.data !== undefined
  const createSearcher = useCreateConversationSearcher()
  const searcher = useRef<ConversationSearcher | null>(null)
  const [result, setResult] = useState<{
    source: SearchableMessage[]
    query: string
    limit: number
    matches: MessageMatch[]
  } | null>(null)
  const [failed, setFailed] = useState(false)
  const { messages, deferred } = useMemo(
    () => (open && indexReady ? buildSearchSource(runs, events, searchIndex.data) : emptySource),
    [open, indexReady, searchIndex.data, runs, events],
  )
  const sameQuery = result?.query === term && result.source === messages
  const matches = sameQuery ? result.matches : []
  // Keep the previous page visible, but wait for the searcher to fill the new page
  // before deciding that deferred messages are needed.
  const current = indexReady && sameQuery && result.limit === limit
  const filter = useMemo(() => createCharacterFilter(term), [term])
  const candidates = useMemo(
    () => deferred.filter((entry) => filter.mayMatch(entry.characters)),
    [deferred, filter],
  )
  const { needsHistory, canChooseFirst, characterIds, bodyIds } = planDeferredReads({
    candidates,
    matches,
    limit,
    canFilter: filter.canFilter,
    ready: Boolean(open && term && current),
  })
  const characters = useMessageCharacters(sessionId, characterIds)
  const bodies = useMessageBodies(sessionId, bodyIds)
  const failedRead = [needsSearchIndex ? searchIndex : undefined, characters, bodies].find(
    (read) => read?.isError,
  )
  useEffect(() => {
    if (!open) {
      if (paged) discardSearchIndex()
      setResult(null)
      setFailed(false)
      return
    }
    const instance = createSearcher(() => setFailed(true))
    searcher.current = instance
    return () => {
      instance.close()
      searcher.current = null
    }
  }, [open, paged, discardSearchIndex, createSearcher])
  useEffect(() => {
    searcher.current?.setMessages(messages)
  }, [messages])
  useEffect(() => {
    if (!term) return
    return searcher.current?.search(term, limit, (matches) =>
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
