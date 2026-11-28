import { runQueue, type Run } from '@/domain/run'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRunGateway } from '@/application/gateway-context'
import { refreshRuns } from '@/application/session-cache'

export function useRunControls(sessionId: string, runs: readonly Run[]) {
  const stop = useStopRun(sessionId)
  const cancel = useCancelQueuedRun(sessionId)
  const { current, active, queuedCount } = runQueue(runs)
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
  const gateway = useRunGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.cancelQueuedRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}

function useStopRun(id: string) {
  const gateway = useRunGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.stopRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}
