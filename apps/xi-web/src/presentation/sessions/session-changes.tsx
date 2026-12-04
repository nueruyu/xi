import type { HistoryRecord } from '@/domain/history'
import {
  FileDiffs,
  RetryNotice,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Grid,
  PreformattedText,
} from 'coding-agent-ui'
import type { useChangeSelection } from './use-change-selection'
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

function RepositoryPatch({ sessionId, event }: { sessionId: string; event: HistoryRecord }) {
  if (event.kind.endsWith('_summary'))
    return (
      <>
        <p>The full patch exceeds 5 MiB. Showing the change summary.</p>
        <PreformattedText className="change-notice">{event.text}</PreformattedText>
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
  selection,
  activeRun,
}: {
  sessionId: string
  selection: ReturnType<typeof useChangeSelection>
  activeRun: boolean
}) {
  const { diffs, scopes } = selection
  return (
    <Grid className="changes-feed">
      {selection.indexError && (
        <RetryNotice
          message={selection.indexError.message}
          label="Retry change list"
          retry={selection.retryIndex}
        />
      )}
      {scopes.length > 1 ? (
        <Select items={scopes} value={selection.runId ?? ''} onValueChange={selection.select}>
          <SelectTrigger className="change-scope" aria-label="Change comparison" size="sm">
            <SelectValue>
              {scopes.find((scope) => scope.value === (selection.runId ?? ''))?.shortLabel}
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
      {activeRun && !selection.runId && (
        <p className="quiet">This run’s workspace snapshot is recorded when it finishes.</p>
      )}
      {diffs.size === 0 && (
        <p className="quiet">
          {selection.loadingIndex
            ? 'Loading changes…'
            : 'No workspace changes have been recorded yet.'}
        </p>
      )}
      {[...diffs].map(([repository, event]) => (
        <section className="diff" key={repository}>
          <h2>{repository}</h2>
          <RepositoryPatch key={event.id} sessionId={sessionId} event={event} />
        </section>
      ))}
    </Grid>
  )
}
