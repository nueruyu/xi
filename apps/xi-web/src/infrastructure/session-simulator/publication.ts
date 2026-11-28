import type { PublicationGateway } from '@/application/ports'
import type { MockSessionStore } from './store'
import type { MockRepositoryAccess } from './repository-access'
import type { ApprovalDecision, PublicationScope, PublicationProposal } from '@/domain/publication'

export class MockPublicationGateway implements PublicationGateway {
  constructor(
    private store: MockSessionStore,
    private access: MockRepositoryAccess,
    private finishProposal: (id: string, proposal: PublicationProposal, allowed: boolean) => void,
  ) {}

  async getPublicationApprovals(id: string) {
    this.store.get(id)
    return this.access.approvals(id)
  }

  async getPublicationDiff(id: string, approvalId: string) {
    const proposal = this.access.pending(id)
    if (proposal?.id !== approvalId)
      throw new Error('This publication request is no longer pending.')
    return {
      baseCommit: 'a'.repeat(40),
      commit: proposal.commit,
      patch:
        'diff --git a/example.py b/example.py\n--- a/example.py\n+++ b/example.py\n@@ -1 +1 @@\n-old_value = 1\n+new_value = 2\n',
    }
  }

  async decidePublication(id: string, approvalId: string, decision: ApprovalDecision) {
    const { proposal, allowed } = this.access.decide(id, approvalId, decision, this.store.get(id))
    this.finishProposal(id, proposal, allowed)
  }

  async revokePublication(id: string, scope: PublicationScope) {
    this.access.revoke(id, scope)
  }
}
