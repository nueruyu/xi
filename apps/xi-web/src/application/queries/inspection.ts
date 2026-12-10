import { skipToken, useQuery, type QueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { toRun } from '@/application/api-mapping'
import { queryKeys } from './keys'

export function useSessionSummaryQuery(id: string, enabled: boolean) {
  const api = useXiApi().sessions
  return useQuery({
    queryKey: queryKeys.sessionSummary(id),
    queryFn: () => api.getSessionSummary(id),
    enabled,
  })
}

export function useRunInspectionQuery(id: string, runId: string | null, enabled: boolean) {
  const api = useXiApi().runs
  return useQuery({
    queryKey: queryKeys.runInspection(id, runId),
    queryFn: runId
      ? async () => {
          const dto = await api.getSessionRun(id, runId)
          return { run: toRun(dto), summary: dto.summary ?? null }
        }
      : skipToken,
    enabled: enabled && runId !== null,
  })
}

export async function invalidateInspection(client: QueryClient, id: string, runId?: string | null) {
  const keys =
    runId === undefined
      ? [queryKeys.sessionSummary(id), queryKeys.runInspections(id)]
      : [runId === null ? queryKeys.sessionSummary(id) : queryKeys.runInspection(id, runId)]
  await Promise.all(
    keys.map(async (queryKey) => {
      // Discard a read that started before the notified commit, including its initial fetch.
      await client.cancelQueries({ queryKey })
      await client.invalidateQueries({ queryKey })
    }),
  )
}
