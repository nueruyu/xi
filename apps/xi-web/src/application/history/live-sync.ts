import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/application/queries'

import { receiveLiveHistory, type CachedSession } from '@/application/session-cache'
import type { LiveHistoryBatch } from '@/application/read-models'

export const runTransitions = new Set([
  'queued',
  'started',
  'usage_updated',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
  'follow_up_accepted',
  'follow_up_delivered',
])

export async function catchUpHistory(
  client: QueryClient,
  id: string,
  serverCursor: number,
  signal: AbortSignal,
  {
    readPage,
    refreshRuns,
  }: {
    readPage: (after: number) => Promise<LiveHistoryBatch | null>
    refreshRuns: () => Promise<void>
  },
) {
  const key = queryKeys.sessionSnapshot(id)
  const after = client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0
  let cursor = after
  let runsChanged = false
  try {
    while (!signal.aborted && cursor < serverCursor) {
      const page = await readPage(cursor)
      if (signal.aborted) break
      if (page === null) {
        await client.invalidateQueries({ queryKey: key })
        break
      }
      const next = page.receivedThrough
      if (next <= cursor) break
      cursor = next
      runsChanged ||= page.events.some((event) => runTransitions.has(event.kind))
      client.setQueryData<CachedSession>(key, (data) => data && receiveLiveHistory(data, page))
    }
  } finally {
    if (runsChanged && !signal.aborted) await refreshRuns()
  }
  return { after, cursor }
}
