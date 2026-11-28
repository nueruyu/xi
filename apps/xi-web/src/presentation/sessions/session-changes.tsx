import { useSessionPatch, type useReviewSelection } from '@/application/session'
import {
  RetryNotice,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  TabsContent,
} from '@/presentation/ui'
import { FileDiffs } from './file-diffs'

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
      {diffs.size === 0 && <p className="quiet">No workspace changes have been recorded yet.</p>}
      {[...diffs].map(([repository, event]) => (
        <section className="diff panel" key={repository}>
          <h2>{repository}</h2>
          {event.kind.endsWith('_unavailable') ? (
            <p role="alert">{event.text}</p>
          ) : event.detail === 'deferred' ? (
            visible && <DeferredPatch sessionId={sessionId} eventId={event.id} />
          ) : event.text ? (
            <FileDiffs patch={event.text} />
          ) : (
            <p className="quiet">No changes.</p>
          )}
        </section>
      ))}
    </TabsContent>
  )
}
