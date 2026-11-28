import type { QueryClient } from '@tanstack/react-query'
import type { SessionDetail, WorkbenchGateway } from './gateway'

export type CachedSession = SessionDetail & { runsCursor?: number }

export const listKey = ['sessions'] as const
export const detailKey = (id: string) => ['session', id] as const
export async function refreshRuns(gateway: WorkbenchGateway, client: QueryClient, id: string) {
  try {
    const { runs, partial, cursor } = await client.fetchQuery({
      queryKey: ['session-runs', id],
      queryFn: async () => {
        // Every event seen before this request is already committed on the server.
        const snapshot = client.getQueryData<CachedSession>(detailKey(id))
        const cursor = snapshot?.events.at(-1)?.id ?? 0
        return { ...(await gateway.getSessionRuns(id, snapshot?.runsCursor)), cursor }
      },
    })
    client.setQueryData<CachedSession>(detailKey(id), (current) => {
      if (!current || (current.runsCursor ?? 0) > cursor) return current
      if (!partial) return { ...current, runs, runsCursor: cursor }
      const remaining = new Map(runs.map((run) => [run.id, run]))
      const updated = current.runs.map((run) => {
        const changed = remaining.get(run.id)
        remaining.delete(run.id)
        return changed ?? run
      })
      return { ...current, runs: [...updated, ...remaining.values()], runsCursor: cursor }
    })
  } catch {
    await client.invalidateQueries({ queryKey: detailKey(id) })
  }
}
