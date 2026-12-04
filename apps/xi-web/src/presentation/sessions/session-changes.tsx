import type { HistoryRecord } from '@/domain/history'
import {
  FileDiffs,
  RetryNotice,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  TabsContent,
} from 'coding-agent-ui'
import type { useReviewSelection } from '@/application/history'
import { useSessionPatch } from '@/application/queries'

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

function RepositoryPatch({
  sessionId,
  event,
  visible,
}: {
  sessionId: string
  event: HistoryRecord
  visible: boolean
}) {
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
  if (event.detail === 'deferred')
    return visible && <DeferredPatch sessionId={sessionId} eventId={event.id} />
  if (event.text) return <FileDiffs patch={event.text} />
  return <p className="quiet">No changes.</p>
}

export function SessionChanges({
  sessionId,
  review,
  activeRun,
  visible,
}: {
  sessionId: string
  review: ReturnType<typeof useReviewSelection>
  activeRun: boolean
  visible: boolean
}) {
  const { diffs, scopes } = review
  return (
    <TabsContent value="changes" className="feed">
      {review.indexError && (
        <RetryNotice
          message={review.indexError.message}
          label="Retry change list"
          retry={review.retryIndex}
        />
      )}
      {scopes.length > 1 && (
        <Select items={scopes} value={review.run ?? ''} onValueChange={review.select}>
          <SelectTrigger className="change-scope" aria-label="Change comparison" size="sm">
            <SelectValue />
          </SelectTrigger>
          <SelectContent align="start">
            {scopes.map((scope) => (
              <SelectItem key={scope.value} value={scope.value}>
                {scope.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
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
          <RepositoryPatch sessionId={sessionId} event={event} visible={visible} />
        </section>
      ))}
    </TabsContent>
  )
}
