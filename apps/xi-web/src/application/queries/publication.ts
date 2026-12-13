import type { PublicationApi } from '@xi/api-client'
import {
  mutationOptions,
  queryOptions,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useCallback } from 'react'
import { useXiApi } from '@/application/api-context'
import type {
  ApprovalDecision,
  ManagedTarget,
  PublicationApprovals,
  PublicationScope,
} from '@/domain/publication'
import { queryKeys } from './keys'

const activeApprovalPollMs = 500
const idleApprovalPollMs = 3000

const publicationQueries = {
  diff: (api: PublicationApi, id: string, approvalId: string) =>
    queryOptions({
      queryKey: queryKeys.publicationDiff(id, approvalId),
      queryFn: async () => {
        const { base_commit, commit, patch } = await api.publicationDiff(id, approvalId)
        return { baseCommit: base_commit, commit, patch }
      },
    }),
  approvals: (api: PublicationApi, id: string, active: boolean) =>
    queryOptions({
      queryKey: queryKeys.approvals(id),
      queryFn: async (): Promise<PublicationApprovals> => {
        const { grants, pending, managed_targets } = await api.publicationApprovals(id)
        return {
          grants,
          managedTargets: managed_targets,
          pending: pending.map(({ run_id, base_branch, can_grant, ...proposal }) => ({
            ...proposal,
            runId: run_id,
            baseBranch: base_branch,
            canGrant: can_grant,
          })),
        }
      },
      refetchInterval: ({ state }) => {
        if (active) return activeApprovalPollMs
        return state.data?.grants.length || state.data?.pending.length ? idleApprovalPollMs : false
      },
    }),
  decide: (api: PublicationApi, id: string) =>
    mutationOptions({
      mutationFn: ({ approvalId, decision }: { approvalId: string; decision: ApprovalDecision }) =>
        api.decidePublication(id, approvalId, { decision }),
    }),
  manage: (api: PublicationApi, id: string) =>
    mutationOptions({
      mutationFn: (target: ManagedTarget & { managed: boolean }) =>
        api.setManagedTarget(id, target),
    }),
  revoke: (api: PublicationApi, id: string) =>
    mutationOptions({ mutationFn: (scope: PublicationScope) => api.revokePublication(id, scope) }),
}

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const api = useXiApi().publications
  return useQuery({ ...publicationQueries.diff(api, sessionId, approvalId), enabled: open })
}

export function usePublicationApprovalQueries(id: string, active: boolean) {
  const api = useXiApi().publications
  const client = useQueryClient()
  const refresh = useCallback(
    () => client.invalidateQueries({ queryKey: queryKeys.approvals(id) }),
    [client, id],
  )
  const query = useQuery(publicationQueries.approvals(api, id, active))
  const decide = useMutation({ ...publicationQueries.decide(api, id), onSettled: refresh })
  const revoke = useMutation({ ...publicationQueries.revoke(api, id), onSettled: refresh })
  const manage = useMutation({ ...publicationQueries.manage(api, id), onSettled: refresh })
  return { query, refresh, decide, revoke, manage }
}
