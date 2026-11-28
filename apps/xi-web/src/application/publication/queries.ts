import { publicationQueries, queryKeys } from '@/application/queries'
import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ApprovalDecision, PublicationScope } from '@/domain/run'
import { useWorkbenchGateway } from '@/application/workbench'

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const gateway = useWorkbenchGateway()
  return useQuery({ ...publicationQueries.diff(gateway, sessionId, approvalId), enabled: open })
}

export function usePublicationApprovals(id: string, active: boolean) {
  const gateway = useWorkbenchGateway()
  const client = useQueryClient()
  const query = useQuery(publicationQueries.approvals(gateway, id, active))
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active)
      void client.invalidateQueries({ queryKey: queryKeys.approvals(id) })
    wasActive.current = active
  }, [active, id, client])
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.approvals(id) })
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
