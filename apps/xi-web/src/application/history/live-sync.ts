import type { QueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/application/queries'

import type { SessionSnapshot } from '@/application/ports'
import { appendActivity, type Activity } from '@/domain/history'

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
    readPage: (after: number) => Promise<readonly Activity[] | null>
    refreshRuns: () => Promise<void>
  },
) {
  const key = queryKeys.sessionSnapshot(id)
  const after = client.getQueryData<SessionSnapshot>(key)?.events.at(-1)?.id ?? 0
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
      const next = page.at(-1)?.id ?? cursor
      if (next <= cursor) break
      cursor = next
      runsChanged ||= page.some((event) => runTransitions.has(event.kind))
      client.setQueryData<SessionSnapshot>(
        key,
        (data) =>
          data && {
            ...data,
            events: page.reduce(appendActivity, data.events),
          },
      )
    }
  } finally {
    if (runsChanged && !signal.aborted) await refreshRuns()
  }
  return { after, cursor }
}
