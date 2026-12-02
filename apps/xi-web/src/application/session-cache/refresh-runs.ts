import { queryKeys, runQueries } from '@/application/queries'
import type { QueryClient } from '@tanstack/react-query'
import type { RunApi } from '@xi/api-client'
import { mergeRunPage, type CachedSession } from './snapshot'

export async function refreshRuns(
  api: Pick<RunApi, 'listSessionRuns'>,
  client: QueryClient,
  id: string,
) {
  try {
    const page = await client.fetchQuery(
      runQueries.list(api, id, () =>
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
