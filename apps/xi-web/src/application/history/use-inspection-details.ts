import {
  useRunInspectionQuery,
  useInferenceInspectionQuery,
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

export function useInferenceInspection(sessionId: string, runId: string, modelRequestId: number) {
  const query = useInferenceInspectionQuery(sessionId, runId, modelRequestId)
  return {
    inference: query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}

export function useToolExecutionInspection(
  sessionId: string,
  target: { runId: string; callId: string; executionId: string } | null,
) {
  const query = useToolExecutionInspectionQuery(sessionId, target)
  return {
    inspection: query.data,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
