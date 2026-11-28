import { publicationQueries, queryKeys } from '@/application/queries'
import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ApprovalDecision, PublicationScope } from '@/domain/publication'
import { usePublicationGateway } from '@/application/gateway-context'

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const gateway = usePublicationGateway()
  return useQuery({ ...publicationQueries.diff(gateway, sessionId, approvalId), enabled: open })
}

export function usePublicationApprovals(
  id: string,
  { active, current, stopping }: { active: boolean; current?: { id: string }; stopping: boolean },
) {
  const gateway = usePublicationGateway()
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
  const pending =
    query.data?.pending.filter((proposal) => !stopping && proposal.runId === current?.id) ?? []
  const decisionExpired = Boolean(
    decide.error &&
    query.data &&
    !query.data.pending.some((proposal) => proposal.id === decide.variables?.approvalId),
  )

  return {
    pending,
    grants: query.data?.grants ?? [],
    busy: decide.isPending || revoke.isPending,
    decisionExpired,
    error:
      (decisionExpired ? undefined : decide.error?.message) ??
      revoke.error?.message ??
      (active ? query.error?.message : undefined),
    decide: decide.mutate,
    revoke: revoke.mutate,
  }
}
