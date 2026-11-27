import { Dialog } from '@base-ui/react/dialog'
import { useState } from 'react'
import { usePublicationDiff } from '@/application/session'
import type { PublicationProposal } from '@/domain/run'
import { FileDiffs } from './file-diffs'
import { Button } from '@/presentation/ui/button'

export function PublicationReview({ sessionId, proposal }: {
  sessionId: string
  proposal: PublicationProposal
}) {
  const [open, setOpen] = useState(false)
  const diff = usePublicationDiff(sessionId, proposal.id, open)
  return <Dialog.Root open={open} onOpenChange={setOpen}>
    <Dialog.Trigger render={<Button size="sm" variant="outline" />}>Review commit</Dialog.Trigger>
    <Dialog.Portal>
      <Dialog.Backdrop className="review-backdrop" />
      <Dialog.Popup className="review-popup">
        <header>
          <Dialog.Title>Review commit</Dialog.Title>
          <Dialog.Close render={<Button size="sm" variant="outline" />}>Close</Dialog.Close>
        </header>
        <Dialog.Description>
          Net file changes for <strong>{proposal.repository}</strong> from the prepared baseline.
          Intermediate commits are not shown.
        </Dialog.Description>
        {diff.isLoading && <p role="status">Loading the proposed changes…</p>}
        {diff.error && <div>
          <p role="alert">{diff.error.message}</p>
          <Button size="sm" variant="outline" onClick={() => void diff.refetch()}>Retry preview</Button>
        </div>}
        {diff.data && <>
          <p className="review-revision"><code>{diff.data.baseCommit.slice(0, 12)}</code> → <code>{diff.data.commit.slice(0, 12)}</code></p>
          {diff.data.patch
            ? <div aria-label="Proposed changes"><FileDiffs patch={diff.data.patch} /></div>
            : <p>No net file changes from the prepared baseline.</p>}
        </>}
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>
}
