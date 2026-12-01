import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { RunGateway } from '@/application/ports'
import type { CachedSession } from '@/application/session-cache'

export const runQueries = {
  list: (
    gateway: Pick<RunGateway, 'getSessionRuns'>,
    id: string,
    cached: () => CachedSession | undefined,
  ) =>
    queryOptions({
      queryKey: queryKeys.runs(id),
      queryFn: async () => {
        // Events seen before this request are already committed on the server.
        const snapshot = cached()
        const cursor = snapshot?.liveResumeCursor ?? 0
        return { ...(await gateway.getSessionRuns(id, snapshot?.runUpdateCursor)), cursor }
      },
    }),
}
