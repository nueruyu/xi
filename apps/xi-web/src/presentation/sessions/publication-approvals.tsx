import type { ApprovalDecision, PublicationProposal, PublicationScope } from '@/domain/publication'
import { ShieldQuestion } from 'lucide-react'
import { Button, Notice } from 'coding-agent-ui'
import { PublicationReview } from './publication-review'

function actionLabel(action: PublicationScope['action']) {
  return { read: 'Read repository', pull_request: 'Open a pull request', push: 'Push commit' }[
    action
  ]
}

export function PublicationApprovals({
  sessionId,
  pending,
  grants,
  busy,
  error,
  notice,
  onDecide,
  onRevoke,
}: {
  sessionId: string
  notice?: string
  pending: readonly PublicationProposal[]
  grants: readonly PublicationScope[]
  busy: boolean
  error?: string
  onDecide: (approvalId: string, decision: ApprovalDecision) => void
  onRevoke: (scope: PublicationScope) => void
}) {
  if (!pending.length && !grants.length && !error && !notice) return null
  return (
    <section className="publication-approvals" aria-label="Publishing approvals">
      {pending.map((proposal) => (
        <article key={proposal.id} className="publication-card">
          <ShieldQuestion size={17} aria-hidden="true" />
          <div className="approval-summary">
            <h2>Approval required</h2>
            <p>
              {actionLabel(proposal.action)} on <strong>{proposal.repository}</strong>
              {proposal.branch && (
                <>
                  {' '}
                  · <code>{proposal.branch}</code>
                </>
              )}
            </p>
          </div>
          <PublicationReview
            sessionId={sessionId}
            proposal={proposal}
            action={actionLabel(proposal.action)}
            error={error}
          >
            <Button
              type="button"
              size="sm"
              disabled={busy}
              onClick={() => onDecide(proposal.id, 'once')}
            >
              Allow once
            </Button>
            {proposal.canGrant !== false && (
              <Button
                type="button"
                size="sm"
                disabled={busy}
                variant="outline"
                onClick={() => onDecide(proposal.id, 'session')}
              >
                Allow for this session
              </Button>
            )}
            <Button
              type="button"
              size="sm"
              disabled={busy}
              variant="outline"
              onClick={() => onDecide(proposal.id, 'deny')}
            >
              Deny
            </Button>
          </PublicationReview>
        </article>
      ))}
      {grants.length > 0 && (
        <details className="publication-grants">
          <summary>Session publishing permissions ({grants.length})</summary>
          <ul>
            {grants.map((scope) => (
              <li key={JSON.stringify(scope)}>
                <span>
                  {actionLabel(scope.action)} · {scope.repository} · <code>{scope.branch}</code>
                </span>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  disabled={busy}
                  aria-label={`Revoke ${actionLabel(scope.action)} for ${scope.repository} on ${scope.branch}`}
                  onClick={() => onRevoke(scope)}
                >
                  Revoke
                </Button>
              </li>
            ))}
          </ul>
        </details>
      )}
      {notice && <Notice>{notice}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
    </section>
  )
}
