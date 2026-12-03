import type { QueryClient } from '@tanstack/react-query'
import type { CachedSession } from '@/application/session-cache'

export function releaseHistoryDetails(
  client: QueryClient,
  sessionId: string,
  previous?: CachedSession,
  next?: CachedSession,
) {
  if (previous?.runs === next?.runs && next) return
  const retained = new Set(next?.runs.map((run) => run.id))
  const evicted = new Set(
    previous?.runs.filter((run) => !retained.has(run.id)).map((run) => run.id),
  )
  if (next && !evicted.size) return
  const evictedEvents = new Set(
    previous?.events.filter((event) => evicted.has(event.runId)).map((event) => event.id),
  )
  client.removeQueries({
    type: 'inactive',
    predicate: (query) => {
      const [kind, id, ref] = query.queryKey
      if (id !== sessionId) return false
      if (kind === 'run-tools') return !next || evicted.has(String(ref))
      if (kind !== 'session-event' && kind !== 'session-patch') return false
      const value = query.state.data
      return (
        !next ||
        evictedEvents.has(Number(ref)) ||
        (value !== null &&
          typeof value === 'object' &&
          'runId' in value &&
          evicted.has(String(value.runId)))
      )
    },
  })
}
