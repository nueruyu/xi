import type {
  ApprovalDecision,
  ManagedTarget,
  PublicationProposal,
  PublicationScope,
} from '@/domain/publication'
import {
  Button,
  Notice,
  ApprovalList,
  ApprovalCard,
  PermissionList,
  PermissionItem,
  Disclosure,
} from 'coding-agent-ui'
import { PublicationReview } from './publication-review'

function actionLabel(action: PublicationScope['action']) {
  return {
    read: 'Read repository',
    pull_request: 'Open a pull request',
    push: 'Push commit',
    pull_request_update: 'Update pull request',
    pull_request_merge: 'Merge pull request',
    issue_write: 'Write issue',
    comment_write: 'Write comment',
    manage_branch: 'Add managed branch',
    manage_pull_request: 'Add managed pull request',
  }[action]
}

export function PublicationApprovals({
  sessionId,
  pending,
  grants,
  managedTargets,
  onManage,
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
  managedTargets?: readonly ManagedTarget[]
  onManage?: (target: ManagedTarget & { managed: boolean }) => void
  busy: boolean
  error?: string
  onDecide: (approvalId: string, decision: ApprovalDecision) => void
  onRevoke: (scope: PublicationScope) => void
}) {
  if (!pending.length && !grants.length && !managedTargets?.length && !error && !notice) return null
  return (
    <ApprovalList label="Publishing approvals">
      {pending.map((proposal) => (
        <ApprovalCard
          key={proposal.id}
          title="Approval required"
          description={
            <>
              {actionLabel(proposal.action)} on <strong>{proposal.repository}</strong>
              {proposal.number != null && <> · #{proposal.number}</>}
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
              {proposal.action === 'manage_branch' || proposal.action === 'manage_pull_request'
                ? 'Add to managed targets'
                : 'Allow once'}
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
              {actionLabel(scope.action)} · {scope.repository} ·{' '}
              <code>
                {scope.branch || (scope.number != null ? '#' + scope.number : '')}
                {scope.comment_id ? ' · ' + scope.comment_id : ''}
              </code>
            </PermissionItem>
          ))}
        </PermissionList>
      )}
      {managedTargets && managedTargets.length > 0 && (
        <Disclosure summary={`Managed repository targets (${managedTargets.length})`}>
          <PermissionList title="Managed branches and pull requests">
            {managedTargets.map((target) => (
              <PermissionItem
                key={JSON.stringify(target)}
                action={
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busy || !onManage}
                    onClick={() => onManage?.({ ...target, managed: false })}
                  >
                    Remove
                  </Button>
                }
              >
                {target.repository} · <code>{target.branch ?? '#' + target.number}</code>
              </PermissionItem>
            ))}
          </PermissionList>
        </Disclosure>
      )}
      {notice && <Notice>{notice}</Notice>}
      {error && <Notice tone="error">{error}</Notice>}
    </ApprovalList>
  )
}
