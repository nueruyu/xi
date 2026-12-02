import type { PublicationApi } from '@xi/api-client'
import { mutationOptions, queryOptions } from '@tanstack/react-query'
import type { ApprovalDecision, PublicationApprovals, PublicationScope } from '@/domain/publication'
import { queryKeys } from './keys'

const activeApprovalPollMs = 500
const idleApprovalPollMs = 3000

export const publicationQueries = {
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
        const { grants, pending } = await api.publicationApprovals(id)
        return {
          grants,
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
  revoke: (api: PublicationApi, id: string) =>
    mutationOptions({ mutationFn: (scope: PublicationScope) => api.revokePublication(id, scope) }),
}
