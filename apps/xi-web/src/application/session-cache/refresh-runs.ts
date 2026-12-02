import { queryKeys, runQueries } from '@/application/queries'
import type { QueryClient } from '@tanstack/react-query'
import type { RunApi } from '@xi/api-client'
import { mergeRunPage, type CachedSession } from './snapshot'

export async function refreshRuns(
  api: Pick<RunApi, 'listSessionRuns'>,
  client: QueryClient,
  id: string,
) {
  const snapshotKey = queryKeys.sessionSnapshot(id)
  if (client.getQueryData<CachedSession>(snapshotKey)?.conversationPage) {
    await client.invalidateQueries({ queryKey: snapshotKey }, { cancelRefetch: false })
    return
  }
  try {
    const page = await client.fetchQuery(
      runQueries.list(api, id, () => client.getQueryData<CachedSession>(snapshotKey)),
    )
    client.setQueryData<CachedSession>(snapshotKey, (current) => mergeRunPage(current, page))
  } catch {
    await client.invalidateQueries({ queryKey: snapshotKey })
  }
}
