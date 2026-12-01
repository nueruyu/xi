import type { ApiSchemas } from '../api.js'
import { HttpError } from '../http.js'
import type { StoredPolicy, StoredPublication, StoredSession } from './models.js'
import { parsePolicy } from './repository-policy.js'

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
    left.branch === right.branch
  )
}

const operationKeys = { read: 'read', pull_request: 'create_pull_request' } as const

function policyOperation(sessionId: string, scope: PublicationScope) {
  if (scope.action !== 'push') return operationKeys[scope.action]
  return scope.branch === 'xi/session-' + sessionId ? 'push.session_branch' : 'push.other_branches'
}

function policyDecision({ session, policy }: MockRepositoryContext, proposal: StoredPublication) {
  const key = policyOperation(session.id, proposal)
  for (const text of [policy.session, policy.environment]) {
    const value = parsePolicy(text, session.repositories).get(proposal.repository)?.get(key)
    if (value) return value
  }
  return undefined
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
    if (decision === 'session') {
      const { action, repository, branch } = proposal
      this.grants.set(id, [...(this.grants.get(id) ?? []), { action, repository, branch }])
    }
    return { proposal, allowed: decision !== 'deny' && policyDecision(detail, proposal) !== 'deny' }
  }

  revoke(id: string, scope: PublicationScope) {
    this.grants.set(
      id,
      (this.grants.get(id) ?? []).filter((grant) => !matches(grant, scope)),
    )
  }
}
