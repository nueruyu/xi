import type { ApiSchemas } from '../api.js'
import { HttpError } from '../http.js'
import {
  managedTargets,
  type StoredPolicy,
  type StoredPublication,
  type StoredSession,
} from './models.js'
import { parsePolicy, repositoryDefaults } from './repository-policy.js'

type PublicationScope = ApiSchemas['PublicationScopeDTO']
type ApprovalDecision = ApiSchemas['DecidePublicationRequest']['decision']

export interface MockRepositoryContext {
  session: StoredSession
  policy: StoredPolicy
}

function matches(left: PublicationScope, right: PublicationScope) {
  return (
    left.action === right.action &&
    left.repository === right.repository &&
    left.branch === right.branch &&
    (left.number ?? null) === (right.number ?? null) &&
    (left.comment_id ?? null) === (right.comment_id ?? null)
  )
}

function policyOperation(
  session: StoredSession,
  scope: PublicationScope,
): keyof typeof repositoryDefaults {
  const managed = managedTargets(session).some(
    (target) =>
      target.repository === scope.repository &&
      (scope.action === 'push' ? target.branch === scope.branch : target.number === scope.number),
  )
  switch (scope.action) {
    case 'read':
      return 'read'
    case 'push':
      return managed ? 'push.managed' : 'push.other'
    case 'pull_request':
      return 'create_pull_request'
    case 'pull_request_update':
      return managed ? 'pull_request.write.managed' : 'pull_request.write.other'
    case 'pull_request_merge':
      return 'pull_request.merge'
    case 'issue_write':
      return 'issue.write'
    case 'comment_write':
      return 'comment.write'
    default:
      throw new Error('Manage requests require a separate approval.')
  }
}

function policyDecision({ session, policy }: MockRepositoryContext, proposal: StoredPublication) {
  if (!session.repositories.includes(proposal.repository)) return 'deny'
  const key = policyOperation(session, proposal)
  for (const text of [policy.session, policy.environment]) {
    const value = parsePolicy(text, session.repositories).get(proposal.repository)?.get(key)
    if (value) return value
  }
  return repositoryDefaults[key] ?? undefined
}

export class MockRepositoryAccess {
  private confirmations = new Map<string, StoredPublication>()
  private grants = new Map<string, PublicationScope[]>()

  pending(id: string) {
    return this.confirmations.get(id)
  }

  cancelPending(id: string) {
    this.confirmations.delete(id)
  }

  clear(id: string) {
    this.cancelPending(id)
    this.grants.delete(id)
  }

  approvals(id: string) {
    const pending = this.pending(id)
    return { pending: pending ? [pending] : [], grants: this.grants.get(id) ?? [] }
  }

  propose(id: string, proposal: StoredPublication, detail: MockRepositoryContext) {
    const mode = policyDecision(detail, proposal)
    if (
      mode === 'allow' ||
      (!mode && this.grants.get(id)?.some((scope) => matches(scope, proposal)))
    )
      return true
    if (mode === 'deny') return false
    this.confirmations.set(id, { ...proposal, canGrant: mode !== 'ask' })
    return undefined
  }

  decide(
    id: string,
    approvalId: string,
    decision: ApprovalDecision,
    detail: MockRepositoryContext,
  ) {
    const proposal = this.pending(id)
    if (proposal?.id !== approvalId)
      throw new HttpError(409, 'Publication approval is no longer pending.')
    if (decision === 'session' && proposal.canGrant === false)
      throw new HttpError(409, 'This policy requires a decision for each operation.')
    this.cancelPending(id)
    const mode = policyDecision(detail, proposal)
    if (decision === 'session' && !mode) {
      const { action, repository, branch, number, comment_id } = proposal
      this.grants.set(id, [
        ...(this.grants.get(id) ?? []),
        { action, repository, branch, number, comment_id },
      ])
    }
    return { proposal, allowed: decision !== 'deny' && mode !== 'deny' }
  }

  revokeTarget(id: string, target: ApiSchemas['ManagedTargetDTO']) {
    this.grants.set(
      id,
      (this.grants.get(id) ?? []).filter(
        (scope) =>
          scope.repository !== target.repository ||
          (target.branch != null ? scope.branch !== target.branch : scope.number !== target.number),
      ),
    )
  }

  revoke(id: string, scope: PublicationScope) {
    this.grants.set(
      id,
      (this.grants.get(id) ?? []).filter((grant) => !matches(grant, scope)),
    )
  }
}
