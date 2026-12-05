import type { ApprovalDecision, PublicationProposal, PublicationScope } from '@/domain/publication'
import {
  Button,
  Notice,
  ApprovalList,
  ApprovalCard,
  PermissionList,
  PermissionItem,
} from 'coding-agent-ui'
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
    <ApprovalList label="Publishing approvals">
      {pending.map((proposal) => (
        <ApprovalCard
          key={proposal.id}
          title="Approval required"
          description={
            <>
              {actionLabel(proposal.action)} on <strong>{proposal.repository}</strong>
              {proposal.branch && (
                <>
                  {' '}
                  · <code>{proposal.branch}</code>
                </>
              )}
            </>
          }
        >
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
        </ApprovalCard>
      ))}
      {grants.length > 0 && (
        <PermissionList title={`Session publishing permissions (${grants.length})`}>
          {grants.map((scope) => (
            <PermissionItem
              key={JSON.stringify(scope)}
              action={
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
              }
            >
              {actionLabel(scope.action)} · {scope.repository} · <code>{scope.branch}</code>
            </PermissionItem>
          ))}
        </PermissionList>
      )}
      {notice && <Notice>{notice}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
    </ApprovalList>
  )
}
