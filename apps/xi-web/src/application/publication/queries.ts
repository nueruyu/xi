import { publicationQueries, queryKeys } from '@/application/queries'
import { useEffect, useRef } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const api = useXiApi().publications
  return useQuery({ ...publicationQueries.diff(api, sessionId, approvalId), enabled: open })
}

export function usePublicationApprovals(
  id: string,
  { active, current, stopping }: { active: boolean; current?: { id: string }; stopping: boolean },
) {
  const api = useXiApi().publications
  const client = useQueryClient()
  const query = useQuery(publicationQueries.approvals(api, id, active))
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active)
      void client.invalidateQueries({ queryKey: queryKeys.approvals(id) })
    wasActive.current = active
  }, [active, id, client])
  const refresh = () => client.invalidateQueries({ queryKey: queryKeys.approvals(id) })
  const decide = useMutation({
    ...publicationQueries.decide(api, id),
    onSettled: refresh,
  })
  const revoke = useMutation({
    ...publicationQueries.revoke(api, id),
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
