import { usePublicationApprovalQueries } from '@/application/queries'
import { useEffect, useRef } from 'react'

export function usePublicationApprovals(
  id: string,
  { active, current, stopping }: { active: boolean; current?: { id: string }; stopping: boolean },
) {
  const { query, refresh, decide, revoke } = usePublicationApprovalQueries(id, active)
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active) void refresh()
    wasActive.current = active
  }, [active, refresh])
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

export function useManagedTargets(id: string) {
  const { query, manage } = usePublicationApprovalQueries(id, false)
  return {
    targets: query.data?.managedTargets ?? [],
    loading: query.isLoading,
    busy: manage.isPending,
    error: manage.error?.message ?? query.error?.message,
    setManaged: manage.mutateAsync,
  }
}
