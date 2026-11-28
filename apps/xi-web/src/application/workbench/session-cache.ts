import { queryKeys, sessionQueries } from '@/application/queries'
import type { QueryClient } from '@tanstack/react-query'
import type { SessionDetail, WorkbenchGateway } from './gateway'

export type CachedSession = SessionDetail & { runsCursor?: number }

export async function refreshRuns(gateway: WorkbenchGateway, client: QueryClient, id: string) {
  try {
    const { runs, partial, cursor } = await client.fetchQuery(
      sessionQueries.runs(gateway, id, () =>
        client.getQueryData<CachedSession>(queryKeys.sessionDetail(id)),
      ),
    )
    client.setQueryData<CachedSession>(queryKeys.sessionDetail(id), (current) => {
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
    await client.invalidateQueries({ queryKey: queryKeys.sessionDetail(id) })
  }
}
