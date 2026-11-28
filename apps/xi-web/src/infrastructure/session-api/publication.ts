import type {
  ApprovalDecision,
  PublicationApprovals,
  PublicationDiff,
  PublicationScope,
} from '@/domain/publication'
import type { ProposalDTO } from './models'
import type { PublicationGateway } from '@/application/ports'
import { request } from '@/infrastructure/http'
import { sessionPath } from './path'

export class HttpPublicationGateway implements PublicationGateway {
  async getPublicationApprovals(id: string): Promise<PublicationApprovals> {
    const data = await request<{ pending: ProposalDTO[]; grants: PublicationScope[] }>(
      `${sessionPath(id)}/publication-approvals`,
    )
    return {
      grants: data.grants,
      pending: data.pending.map(({ run_id, base_branch, can_grant, ...proposal }) => ({
        ...proposal,
        canGrant: can_grant,
        runId: run_id,
        baseBranch: base_branch,
      })),
    }
  }

  async getPublicationDiff(id: string, approvalId: string): Promise<PublicationDiff> {
    const { base_commit, commit, patch } = await request<{
      base_commit: string
      commit: string
      patch: string
    }>(`${sessionPath(id)}/publication-approvals/${encodeURIComponent(approvalId)}/diff`)
    return { baseCommit: base_commit, commit, patch }
  }

  async decidePublication(
    id: string,
    approvalId: string,
    decision: ApprovalDecision,
  ): Promise<void> {
    await request<void>(
      `${sessionPath(id)}/publication-approvals/${encodeURIComponent(approvalId)}`,
      'POST',
      { decision },
    )
  }

  async revokePublication(id: string, scope: PublicationScope): Promise<void> {
    await request<void>(`${sessionPath(id)}/publication-approvals/revoke`, 'POST', scope)
  }
}
