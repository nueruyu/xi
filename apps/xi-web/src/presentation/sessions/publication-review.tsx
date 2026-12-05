import { shortCommit } from './format'
import {
  Button,
  Dialog,
  DialogClose,
  DialogDescription,
  DialogContent,
  DialogTitle,
  DialogTrigger,
  FileDiffs,
  ScrollArea,
  DescriptionList,
  DescriptionItem,
  Disclosure,
  RetryNotice,
  Notice,
} from 'coding-agent-ui'
import { useState } from 'react'
import { usePublicationDiff } from '@/application/queries'
import type { PublicationProposal } from '@/domain/publication'

const reviewDialog = {
  size: 'large',
  scroll: 'content',
  className: 'review-popup',
  showCloseButton: false,
} as const

const permissionNotice =
  'Session permission applies to this action, repository and branch until revoked or the server restarts.'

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
      <DialogContent {...reviewDialog}>
        <header>
          <DialogTitle>Review request</DialogTitle>
          <DialogClose render={<Button size="sm" variant="outline" />}>Close</DialogClose>
        </header>
        <ScrollArea className="review-body">
          <DialogDescription>
            {action} on <strong>{proposal.repository}</strong>
          </DialogDescription>
          <DescriptionList className="proposal-fields">
            {Object.entries({
              Branch: proposal.branch,
              'PR base': proposal.baseBranch,
              Commit: proposal.commit,
              'PR title': proposal.title,
            }).map(
              ([label, value]) =>
                value && (
                  <DescriptionItem key={label} label={label}>
                    {value}
                  </DescriptionItem>
                ),
            )}
          </DescriptionList>
          {proposal.body && (
            <Disclosure summary="Proposed PR description">
              <p>{proposal.body}</p>
            </Disclosure>
          )}
          {proposal.canGrant !== false && (
            <Notice tone="muted">{permissionNotice}</Notice>
          )}
          {proposal.commit && <h3>Changes since the prepared baseline</h3>}
          {diff.isLoading && <Notice>Loading the proposed changes…</Notice>}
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
        </ScrollArea>
        <footer>
          {error && <Notice tone="error">{error}</Notice>}
          <div className="publication-actions">{children}</div>
        </footer>
      </DialogContent>
    </Dialog>
  )
}
