import { shortCommit } from './format'
import {
  Button,
  Dialog,
  DialogClose,
  DialogDescription,
  DialogOverlay,
  DialogPopup,
  DialogPortal,
  DialogTitle,
  DialogTrigger,
  FileDiffs,
  RetryNotice,
} from 'coding-agent-ui'
import { useState } from 'react'
import { usePublicationDiff } from '@/application/publication'
import type { PublicationProposal } from '@/domain/publication'

export function PublicationReview({
  sessionId,
  proposal,
  children,
  action,
  error,
}: {
  sessionId: string
  action: string
  error?: string
  children: React.ReactNode
  proposal: PublicationProposal
}) {
  const [open, setOpen] = useState(false)
  const diff = usePublicationDiff(sessionId, proposal.id, open && Boolean(proposal.commit))
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" variant="outline" />}>Review request</DialogTrigger>
      <DialogPortal>
        <DialogOverlay />
        <DialogPopup className="review-popup">
          <header>
            <DialogTitle>Review request</DialogTitle>
            <DialogClose render={<Button size="sm" variant="outline" />}>Close</DialogClose>
          </header>
          <div className="review-body">
            <DialogDescription>
              {action} on <strong>{proposal.repository}</strong>
            </DialogDescription>
            <dl className="proposal-fields">
              {Object.entries({
                Branch: proposal.branch,
                'PR base': proposal.baseBranch,
                Commit: proposal.commit,
                'PR title': proposal.title,
              }).map(
                ([label, value]) =>
                  value && (
                    <div key={label}>
                      <dt>{label}</dt>
                      <dd>{value}</dd>
                    </div>
                  ),
              )}
            </dl>
            {proposal.body && (
              <details>
                <summary>Proposed PR description</summary>
                <p>{proposal.body}</p>
              </details>
            )}
            {proposal.canGrant !== false && (
              <p className="quiet">
                Session permission applies to this action, repository and branch until revoked or
                the server restarts.
              </p>
            )}
            {proposal.commit && <h3>Changes since the prepared baseline</h3>}
            {diff.isLoading && <p role="status">Loading the proposed changes…</p>}
            {diff.error && (
              <RetryNotice
                message={diff.error.message}
                label="Retry preview"
                retry={() => void diff.refetch()}
              />
            )}
            {diff.data && (
              <>
                <p className="review-revision">
                  <code>{shortCommit(diff.data.baseCommit)}</code> →{' '}
                  <code>{shortCommit(diff.data.commit)}</code>
                </p>
                {diff.data.patch ? (
                  <div aria-label="Proposed changes">
                    <FileDiffs patch={diff.data.patch} />
                  </div>
                ) : (
                  <p>No net file changes from the prepared baseline.</p>
                )}
              </>
            )}
          </div>
          <footer>
            {error && <p role="alert">{error}</p>}
            <div className="publication-actions">{children}</div>
          </footer>
        </DialogPopup>
      </DialogPortal>
    </Dialog>
  )
}
