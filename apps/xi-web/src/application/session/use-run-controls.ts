import { Run } from '@/domain/run'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { usePublicationApprovals } from '@/application/publication'
import { refreshRuns, useWorkbenchGateway } from '@/application/workbench'

export function useRunControls(sessionId: string, runs: readonly Run[]) {
  const stop = useStopRun(sessionId)
  const cancel = useCancelQueuedRun(sessionId)
  const current = runs.find((run) => run.status === 'running' || run.status === 'stopping')
  const active = runs.some(Run.isActive)
  const stopping = current?.status === 'stopping' || stop.isPending
  const approvals = usePublicationApprovals(sessionId, active)
  const pending =
    approvals.query.data?.pending.filter(
      (proposal) => !stopping && proposal.runId === current?.id,
    ) ?? []
  const decisionExpired = Boolean(
    approvals.decide.error &&
    approvals.query.data &&
    !approvals.query.data.pending.some(
      (proposal) => proposal.id === approvals.decide.variables?.approvalId,
    ),
  )

  return {
    current,
    active,
    stopping,
    pending,
    queuedCount: runs.filter((run) => run.status === 'queued').length,
    stop: stop.mutate,
    cancel: cancel.mutate,
    cancellingId: cancel.isPending ? cancel.variables : undefined,
    error: (stop.error ?? cancel.error)?.message,
    approvals: {
      pending,
      grants: approvals.query.data?.grants ?? [],
      busy: approvals.decide.isPending || approvals.revoke.isPending,
      decisionExpired,
      error:
        (decisionExpired ? undefined : approvals.decide.error?.message) ??
        approvals.revoke.error?.message ??
        (active ? approvals.query.error?.message : undefined),
      decide: approvals.decide.mutate,
      revoke: approvals.revoke.mutate,
    },
  }
}

function useCancelQueuedRun(id: string) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.cancelQueuedRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}

function useStopRun(id: string) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.stopRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}
