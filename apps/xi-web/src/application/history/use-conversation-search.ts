import { useEffect, useMemo, useRef, useState } from 'react'
import type { Run } from '@/domain/run'
import type { TranscriptEntry } from '@/domain/history'
import { archiveSearchFilter } from './search-characters'
import { searchSource } from './search-source'
import { archiveRead } from './archive-read'
import type { Match, SearchMessage } from './conversation-search'
import { useMessageBodies, useMessageCharacters } from './transcript-queries'

export function useConversationSearch(
  sessionId: string,
  runs: readonly Run[],
  byRun: ReadonlyMap<string, readonly TranscriptEntry[]>,
  open: boolean,
  term: string,
  limit: number,
) {
  const worker = useRef<Worker | null>(null)
  const sequence = useRef(0)
  const [result, setResult] = useState<{
    source: SearchMessage[]
    query: string
    limit: number
    matches: Match[]
  } | null>(null)
  const [failed, setFailed] = useState(false)
  const { messages, deferred } = useMemo(
    () => searchSource(open ? runs : [], byRun),
    [open, runs, byRun],
  )
  const sameQuery = result?.query === term && result.source === messages
  const matches = sameQuery ? result.matches : []
  // Keep the previous page visible, but wait for the worker to fill the new page
  // before deciding that archived messages are needed.
  const current = sameQuery && result.limit === limit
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
  const historyError = characters.error?.message ?? bodies.error?.message
  const retryHistory = () => void (characters.error ? characters.refetch() : bodies.refetch())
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
