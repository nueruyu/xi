import type { ApiSchemas, PublicationApi } from '../api.js'
import { HttpError } from '../http.js'
import { publicationDto, type StoredPublication } from './models.js'
import type { MockSessionStore } from './store.js'
import type { MockRepositoryAccess } from './repository-access.js'

export class MockPublicationApi implements PublicationApi {
  constructor(
    private store: MockSessionStore,
    private access: MockRepositoryAccess,
    private finishProposal: (id: string, proposal: StoredPublication, allowed: boolean) => void,
  ) {}

  async publicationApprovals(id: string) {
    this.store.get(id)
    const { pending, grants } = this.access.approvals(id)
    return { pending: pending.map(publicationDto), grants }
  }

  async publicationDiff(id: string, approvalId: string) {
    const proposal = this.access.pending(id)
    if (proposal?.id !== approvalId)
      throw new HttpError(404, 'This publication request is no longer pending.')
    return {
      base_commit: 'a'.repeat(40),
      commit: proposal.commit,
      patch:
        'diff --git a/example.py b/example.py\n--- a/example.py\n+++ b/example.py\n@@ -1 +1 @@\n-old_value = 1\n+new_value = 2\n',
    }
  }

  async decidePublication(
    id: string,
    approvalId: string,
    { decision }: ApiSchemas['DecidePublicationRequest'],
  ) {
    const { proposal, allowed } = this.access.decide(id, approvalId, decision, this.store.get(id))
    this.finishProposal(id, proposal, allowed)
  }

  async revokePublication(id: string, scope: ApiSchemas['PublicationScopeDTO']) {
    this.access.revoke(id, scope)
  }
}
