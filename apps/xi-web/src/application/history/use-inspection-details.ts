import {
  useRunInspectionQuery,
  useSessionSummaryQuery,
  useSessionUsageQuery,
  useToolExecutionInspectionQuery,
} from '@/application/queries'

export function useSessionSummary(sessionId: string, enabled = true) {
  const query = useSessionSummaryQuery(sessionId, enabled)
  return {
    summary: query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useRunSummary(sessionId: string, runId: string) {
  const query = useRunInspectionQuery(sessionId, runId, ({ run, summary }) => ({
    summary,
    modelProfile: run.modelProfile,
  }))
  return {
    ...query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useRunUsage(sessionId: string, runId: string) {
  const query = useRunInspectionQuery(sessionId, runId, ({ run }) => ({
    usage: run.usage,
    metrics: run.metrics,
  }))
  return {
    ...query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useSessionUsage(sessionId: string) {
  return useSessionUsageQuery(sessionId).data
}

export function useToolExecutionInspection(
  sessionId: string,
  runId: string,
  callId: string,
  executionId: string,
) {
  const query = useToolExecutionInspectionQuery(sessionId, runId, callId, executionId)
  return {
    inspection: query.data,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
