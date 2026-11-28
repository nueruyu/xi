import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ApprovalDecision, PublicationScope } from '@/domain/run'
import { useWorkbenchGateway } from '@/application/workbench'

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const gateway = useWorkbenchGateway()
  return useQuery({
    queryKey: ['publication-diff', sessionId, approvalId],
    queryFn: () => gateway.getPublicationDiff(sessionId, approvalId),
    enabled: open,
  })
}

export function usePublicationApprovals(id: string, active: boolean) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  const queryKey = ['publication-approvals', id] as const
  const query = useQuery({
    queryKey,
    queryFn: () => gateway.getPublicationApprovals(id),
    refetchInterval: ({ state }) => {
      if (active) return 500
      return state.data?.grants.length || state.data?.pending.length ? 3000 : false
    },
  })
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active)
      void client.invalidateQueries({ queryKey: ['publication-approvals', id] })
    wasActive.current = active
  }, [active, id, client])
  const refresh = () => client.invalidateQueries({ queryKey })
  const decide = useMutation({
    mutationFn: ({ approvalId, decision }: { approvalId: string; decision: ApprovalDecision }) =>
      gateway.decidePublication(id, approvalId, decision),
    onSettled: refresh,
  })
  const revoke = useMutation({
    mutationFn: (scope: PublicationScope) => gateway.revokePublication(id, scope),
    onSettled: refresh,
  })
  return { query, decide, revoke }
}
