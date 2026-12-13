import type { ApiSchemas, PublicationApi } from '../api.js'
import { HttpError } from '../http.js'
import { managedTargets, publicationDto, type StoredPublication } from './models.js'
import type { MockSessionStore } from './store.js'
import type { MockRepositoryAccess } from './repository-access.js'

export class MockPublicationApi implements PublicationApi {
  constructor(
    private store: MockSessionStore,
    private access: MockRepositoryAccess,
    private finishProposal: (id: string, proposal: StoredPublication, allowed: boolean) => void,
  ) {}

  async publicationApprovals(id: string) {
    const { session } = this.store.get(id)
    const { pending, grants } = this.access.approvals(id)
    const targets = managedTargets(session)
    return { pending: pending.map(publicationDto), grants, managed_targets: targets }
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

  async setManagedTarget(id: string, request: ApiSchemas['SetManagedTargetRequest']) {
    const { managed, ...target } = request
    const detail = this.store.get(id)
    if (!detail.session.repositories.includes(target.repository)) {
      throw new HttpError(422, 'Repository is not registered.')
    }
    if (
      Boolean(target.branch) === (target.number != null) ||
      (target.number != null && (!Number.isInteger(target.number) || target.number <= 0))
    ) {
      throw new HttpError(422, 'Specify exactly one branch or pull request number.')
    }
    const targets = managedTargets(detail.session).filter(
      (item) =>
        item.repository !== target.repository ||
        (item.branch ?? null) !== (target.branch ?? null) ||
        (item.number ?? null) !== (target.number ?? null),
    )
    if (managed) targets.push(target)
    else this.access.revokeTarget(id, target)
    this.store.put({ ...detail, session: { ...detail.session, managedTargets: targets } })
  }

  async revokePublication(id: string, scope: ApiSchemas['PublicationScopeDTO']) {
    this.access.revoke(id, scope)
  }
}
