import { runQueue, type Run } from '@/domain/run'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { runQueries } from '@/application/queries'
import { refreshRuns } from '@/application/session-cache'

type QueueSummary = {
  current?: Pick<Run, 'id' | 'status'>
  queuedCount: number
}

export function useRunControls(sessionId: string, runs: readonly Run[], queue?: QueueSummary) {
  const stop = useStopRun(sessionId)
  const cancel = useCancelQueuedRun(sessionId)
  const { current, queuedCount } = queue ?? runQueue(runs)
  const active = Boolean(current) || queuedCount > 0
  const stopping = current?.status === 'stopping' || stop.isPending
  return {
    current,
    active,
    stopping,
    queuedCount,
    stop: stop.mutate,
    cancel: cancel.mutate,
    cancellingId: cancel.isPending ? cancel.variables : undefined,
    error: (stop.error ?? cancel.error)?.message,
  }
}

function useCancelQueuedRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.cancel(api, id),
    onSettled: () => refreshRuns(api, client, id),
  })
}

function useStopRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.stop(api, id),
    onSettled: () => refreshRuns(api, client, id),
  })
}
