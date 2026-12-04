import { runQueue, type Run } from '@/domain/run'
import { useCancelQueuedRun, useStopRun } from '@/application/queries'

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
