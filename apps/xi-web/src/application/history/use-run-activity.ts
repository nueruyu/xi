import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useSessionHistoryGateway } from '@/application/gateway-context'
import { recentRunWindowSize, type SessionSnapshot } from '@/application/ports'
import { historyQueries, queryKeys } from '@/application/queries'
import { mergeArchivedActivity, type CachedSession } from '@/application/session-cache'
import type { Run } from '@/domain/run'
import { loadRunActivity } from './load-run-activity'

export function useRunActivity(id: string) {
  const gateway = useSessionHistoryGateway()
  const client = useQueryClient()
  const revision = useRef(0)
  const inFlight = useRef<number | null>(null)
  const [loading, setLoading] = useState(false)
  const [failure, setFailure] = useState<{ message: string; retry: () => void } | null>(null)

  async function open(runs: readonly Run[], reveal: () => void, replace = false) {
    if (inFlight.current !== null && !replace) return
    const request = ++revision.current
    const key = queryKeys.sessionSnapshot(id)
    const known = new Set(client.getQueryData<CachedSession>(key)?.loadedActivityRuns)
    const missing = runs.map((run) => run.id).filter((runId) => !known.has(runId))
    setFailure(null)
    if (!missing.length) {
      inFlight.current = null
      setLoading(false)
      reveal()
      return
    }
    inFlight.current = request
    setLoading(true)
    try {
      for (
        let offset = 0;
        offset < missing.length && request === revision.current;
        offset += recentRunWindowSize
      ) {
        const ids = missing.slice(offset, offset + recentRunWindowSize)
        const events = await client.fetchQuery(
          historyQueries.runActivity(id, ids, () =>
            loadRunActivity((after) => gateway.getActivityPage(id, after, ids)),
          ),
        )
        const searched = client.getQueryData<SessionSnapshot>(queryKeys.conversationSearch(id))
        const restored = new Map(
          searched?.events.filter((event) => !event.textDeferred).map((event) => [event.id, event]),
        )
        const hydrated = events.map((event) =>
          event.textDeferred ? (restored.get(event.id) ?? event) : event,
        )
        client.setQueryData<CachedSession>(
          key,
          (data) =>
            data && {
              ...data,
              loadedActivityRuns: [...new Set([...(data.loadedActivityRuns ?? []), ...ids])],
              events: mergeArchivedActivity(data.events, hydrated),
            },
        )
      }
      if (request === revision.current) reveal()
    } catch (error) {
      if (request === revision.current)
        setFailure({
          message: error instanceof Error ? error.message : 'Could not load earlier history.',
          retry: () => void open(runs, reveal, replace),
        })
    } finally {
      if (inFlight.current === request) {
        inFlight.current = null
        setLoading(false)
      }
    }
  }

  function cancel() {
    revision.current++
    inFlight.current = null
    setLoading(false)
    setFailure(null)
  }

  return { open, loading, failure, cancel }
}
