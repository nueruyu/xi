import { shortCommit } from './format'
import {
  Button,
  Dialog,
  DialogDescription,
  DialogTrigger,
  FileDiffs,
  ReviewDialog,
  DescriptionList,
  RevisionRange,
  DescriptionItem,
  Disclosure,
  RetryNotice,
  Notice,
} from 'coding-agent-ui'
import { useState } from 'react'
import { usePublicationReview } from '@/application/publication'
import type { PublicationProposal } from '@/domain/publication'

const permissionNotice =
  'Session permission applies to this action, repository and target until revoked or the server restarts.'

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
  const {
    diff,
    loading,
    error: loadError,
    reload,
  } = usePublicationReview(sessionId, proposal, open)
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger render={<Button size="sm" variant="outline" />}>Review request</DialogTrigger>
      <ReviewDialog
        title="Review request"
        actions={children}
        error={error && <Notice tone="error">{error}</Notice>}
      >
        <DialogDescription>
          {action} on <strong>{proposal.repository}</strong>
        </DialogDescription>
        <DescriptionList variant="metadata">
          {Object.entries({
            Branch: proposal.branch,
            'Issue / PR': proposal.number == null ? undefined : '#' + proposal.number,
            'Comment ID': proposal.comment_id,
            Operation: proposal.operation,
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
        {proposal.changes && (
          <Disclosure summary="Proposed changes">
            <pre>{proposal.changes}</pre>
          </Disclosure>
        )}
        {proposal.body && (
          <Disclosure summary="Proposed PR description">
            <p>{proposal.body}</p>
          </Disclosure>
        )}
        {proposal.canGrant !== false && <Notice tone="muted">{permissionNotice}</Notice>}
        {proposal.commit && <h3>Changes since the prepared baseline</h3>}
        {loading && <Notice>Loading the proposed changes…</Notice>}
        {loadError && <RetryNotice message={loadError} label="Retry preview" retry={reload} />}
        {diff && (
          <>
            <RevisionRange before={shortCommit(diff.baseCommit)} after={shortCommit(diff.commit)} />
            {diff.patch ? (
              <FileDiffs patch={diff.patch} label="Proposed changes" />
            ) : (
              <p>No net file changes from the prepared baseline.</p>
            )}
          </>
        )}
      </ReviewDialog>
    </Dialog>
  )
}
