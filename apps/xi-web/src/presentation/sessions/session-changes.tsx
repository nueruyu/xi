import { Maximize2, Minimize2, X } from 'lucide-react'
import type { RefObject } from 'react'
import type { HistoryRecord } from '@/domain/history'
import {
  FileDiffs,
  RetryNotice,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Button,
} from 'coding-agent-ui'
import { useSessionPatch, type useReviewSelection } from '@/application/history'

function DeferredPatch({ sessionId, eventId }: { sessionId: string; eventId: number }) {
  const query = useSessionPatch(sessionId, eventId)
  if (query.isError)
    return (
      <RetryNotice
        message={query.error.message}
        label="Retry patch"
        retry={() => void query.refetch()}
      />
    )
  if (query.data === undefined) return <p role="status">Loading patch…</p>
  return query.data ? <FileDiffs patch={query.data} /> : <p className="quiet">No changes.</p>
}

function RepositoryPatch({ sessionId, event }: { sessionId: string; event: HistoryRecord }) {
  if (event.kind.endsWith('_summary'))
    return (
      <>
        <p>The full patch exceeds 5 MiB. Showing the change summary.</p>
        <pre className="change-notice">{event.text}</pre>
      </>
    )
  if (event.kind.endsWith('_unavailable'))
    return (
      <p className="change-notice" role="alert">
        {event.text}
      </p>
    )
  if (event.detail === 'deferred') return <DeferredPatch sessionId={sessionId} eventId={event.id} />
  if (event.text) return <FileDiffs patch={event.text} />
  return <p className="quiet">No changes.</p>
}

export function SessionChanges({
  sessionId,
  review,
  activeRun,
  canExpand,
  expanded,
  toggleExpanded,
  close,
  closeRef,
}: {
  sessionId: string
  review: ReturnType<typeof useReviewSelection>
  activeRun: boolean
  canExpand: boolean
  expanded: boolean
  toggleExpanded: () => void
  close: () => void
  closeRef: RefObject<HTMLButtonElement | null>
}) {
  const { diffs, scopes } = review
  return (
    <aside
      id="session-changes"
      className="changes-pane"
      aria-label="Changes"
      onKeyDown={(event) => {
        if (
          event.key === 'Escape' &&
          !event.defaultPrevented &&
          event.target instanceof Element &&
          !event.target.closest('[role="listbox"]')
        ) {
          event.stopPropagation()
          close()
        }
      }}
    >
      <header className="changes-heading">
        <h2>Changes</h2>
        {canExpand && (
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label={expanded ? 'Restore split view' : 'Expand changes'}
            onClick={toggleExpanded}
          >
            {expanded ? <Minimize2 /> : <Maximize2 />}
          </Button>
        )}
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label="Close changes"
          ref={closeRef}
          onClick={close}
        >
          <X />
        </Button>
      </header>
      <div className="changes-feed">
        {review.indexError && (
          <RetryNotice
            message={review.indexError.message}
            label="Retry change list"
            retry={review.retryIndex}
          />
        )}
        {scopes.length > 1 ? (
          <Select items={scopes} value={review.run ?? ''} onValueChange={review.select}>
            <SelectTrigger className="change-scope" aria-label="Change comparison" size="sm">
              <SelectValue>
                {scopes.find((scope) => scope.value === (review.run ?? ''))?.shortLabel}
              </SelectValue>
            </SelectTrigger>
            <SelectContent align="start">
              {scopes.map((scope) => (
                <SelectItem key={scope.value} value={scope.value}>
                  {scope.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <p className="quiet">{scopes[0].label}</p>
        )}
        {activeRun && !review.run && (
          <p className="quiet">This run’s workspace snapshot is recorded when it finishes.</p>
        )}
        {diffs.size === 0 && (
          <p className="quiet">
            {review.loadingIndex
              ? 'Loading changes…'
              : 'No workspace changes have been recorded yet.'}
          </p>
        )}
        {[...diffs].map(([repository, event]) => (
          <section className="diff panel" key={repository}>
            <h2>{repository}</h2>
            <RepositoryPatch key={event.id} sessionId={sessionId} event={event} />
          </section>
        ))}
      </div>
    </aside>
  )
}
