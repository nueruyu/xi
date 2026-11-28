import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { PublicationGateway } from '@/application/ports'

const activeApprovalPollMs = 500
const idleApprovalPollMs = 3000

export const publicationQueries = {
  diff: (gateway: PublicationGateway, id: string, approvalId: string) =>
    queryOptions({
      queryKey: queryKeys.publicationDiff(id, approvalId),
      queryFn: () => gateway.getPublicationDiff(id, approvalId),
    }),
  approvals: (gateway: PublicationGateway, id: string, active: boolean) =>
    queryOptions({
      queryKey: queryKeys.approvals(id),
      queryFn: () => gateway.getPublicationApprovals(id),
      refetchInterval: ({ state }) => {
        if (active) return activeApprovalPollMs
        return state.data?.grants.length || state.data?.pending.length ? idleApprovalPollMs : false
      },
    }),
}
