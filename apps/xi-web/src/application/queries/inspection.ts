import { skipToken, useQuery } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { toRun } from '@/application/api-mapping'
import { queryKeys } from './keys'

const summaryPollMs = 3000

export function useSessionSummaryQuery(id: string, enabled: boolean) {
  const api = useXiApi().sessions
  return useQuery({
    queryKey: queryKeys.sessionSummary(id),
    queryFn: () => api.getSessionSummary(id),
    enabled,
    refetchInterval: enabled ? summaryPollMs : false,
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
    refetchInterval: enabled && runId !== null ? summaryPollMs : false,
  })
}
