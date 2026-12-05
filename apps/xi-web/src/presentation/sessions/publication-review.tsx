import { shortCommit } from './format'
import {
  Button,
  Dialog,
  DialogDescription,
  DialogTrigger,
  FileDiffs,
  ReviewDialog,
  ReviewFields,
  RevisionRange,
  ReviewChanges,
  DescriptionItem,
  Disclosure,
  RetryNotice,
  Notice,
} from 'coding-agent-ui'
import { useState } from 'react'
import { usePublicationDiff } from '@/application/queries'
import type { PublicationProposal } from '@/domain/publication'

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
      <ReviewDialog
        title="Review request"
        actions={children}
        error={error && <Notice tone="error">{error}</Notice>}
      >
        <DialogDescription>
          {action} on <strong>{proposal.repository}</strong>
        </DialogDescription>
        <ReviewFields>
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
        </ReviewFields>
        {proposal.body && (
          <Disclosure summary="Proposed PR description">
            <p>{proposal.body}</p>
          </Disclosure>
        )}
        {proposal.canGrant !== false && <Notice tone="muted">{permissionNotice}</Notice>}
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
            <RevisionRange
              before={shortCommit(diff.data.baseCommit)}
              after={shortCommit(diff.data.commit)}
            />
            {diff.data.patch ? (
              <ReviewChanges>
                <FileDiffs patch={diff.data.patch} />
              </ReviewChanges>
            ) : (
              <p>No net file changes from the prepared baseline.</p>
            )}
          </>
        )}
      </ReviewDialog>
    </Dialog>
  )
}
