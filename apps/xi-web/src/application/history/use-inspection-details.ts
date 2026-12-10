import { useRunInspectionQuery, useSessionSummaryQuery } from '@/application/queries'

export function useSessionSummary(sessionId: string, enabled: boolean) {
  const query = useSessionSummaryQuery(sessionId, enabled)
  return {
    summary: query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useInspectedRun(sessionId: string, runId: string | null, enabled: boolean) {
  const query = useRunInspectionQuery(sessionId, runId, enabled)
  return {
    run: query.data?.run,
    summary: query.data?.summary,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
