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
}: {
  sessionId: string
  proposal: PublicationProposal
}) {
  const [open, setOpen] = useState(false)
  const diff = usePublicationDiff(sessionId, proposal.id, open)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" variant="outline" />}>Review commit</DialogTrigger>
      <DialogPortal>
        <DialogOverlay />
        <DialogPopup className="review-popup">
          <header>
            <DialogTitle>Review commit</DialogTitle>
            <DialogClose render={<Button size="sm" variant="outline" />}>Close</DialogClose>
          </header>
          <DialogDescription>
            Net file changes for <strong>{proposal.repository}</strong> from the prepared baseline.
            Intermediate commits are not shown.
          </DialogDescription>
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
        </DialogPopup>
      </DialogPortal>
    </Dialog>
  )
}
