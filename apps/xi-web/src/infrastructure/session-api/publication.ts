import type { XiApiClient } from '@xi/api-client'
import type {
  ApprovalDecision,
  PublicationApprovals,
  PublicationDiff,
  PublicationScope,
} from '@/domain/publication'
import type { PublicationGateway } from '@/application/ports'

export class HttpPublicationGateway implements PublicationGateway {
  constructor(private readonly api: XiApiClient) {}

  async getPublicationApprovals(id: string): Promise<PublicationApprovals> {
    const data = await this.api.publicationApprovals(id)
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
    const { base_commit, commit, patch } = await this.api.publicationDiff(id, approvalId)
    return { baseCommit: base_commit, commit, patch }
  }

  decidePublication(id: string, approvalId: string, decision: ApprovalDecision): Promise<void> {
    return this.api.decidePublication(id, approvalId, { decision })
  }

  revokePublication(id: string, scope: PublicationScope): Promise<void> {
    return this.api.revokePublication(id, scope)
  }
}
