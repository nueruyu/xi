import { queryKeys, runQueries } from '@/application/queries'
import type { QueryClient } from '@tanstack/react-query'
import type { RunGateway } from '@/application/ports'
import { mergeRunPage, type CachedSession } from './snapshot'

export async function refreshRuns(
  gateway: Pick<RunGateway, 'getSessionRuns'>,
  client: QueryClient,
  id: string,
) {
  try {
    const page = await client.fetchQuery(
      runQueries.list(gateway, id, () =>
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
      ),
    )
    client.setQueryData<CachedSession>(queryKeys.sessionSnapshot(id), (current) =>
      mergeRunPage(current, page),
    )
  } catch {
    await client.invalidateQueries({ queryKey: queryKeys.sessionSnapshot(id) })
  }
}
