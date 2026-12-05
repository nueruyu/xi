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
  RepositoryChanges,
  Text,
  Notice,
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
  if (query.data === undefined) return <Notice>Loading patch…</Notice>
  return query.data ? (
    <FileDiffs patch={query.data} />
  ) : (
    <Text as="p" tone="muted">
      No changes.
    </Text>
  )
}

function RepositoryPatch({ sessionId, event }: { sessionId: string; event: HistoryRecord }) {
  if (event.kind.endsWith('_summary'))
    return (
      <>
        <p>The full patch exceeds 5 MiB. Showing the change summary.</p>
        <PreformattedText variant="surface">{event.text}</PreformattedText>
      </>
    )
  if (event.kind.endsWith('_unavailable'))
    return (
      <Notice tone="error" preserveWhitespace>
        {event.text}
      </Notice>
    )
  if (event.detail === 'deferred') return <DeferredPatch sessionId={sessionId} eventId={event.id} />
  if (event.text) return <FileDiffs patch={event.text} />
  return (
    <Text as="p" tone="muted">
      No changes.
    </Text>
  )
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
    <Grid>
      {selection.indexError && (
        <RetryNotice
          message={selection.indexError.message}
          label="Retry change list"
          retry={selection.retryIndex}
        />
      )}
      {scopes.length > 1 ? (
        <Select items={scopes} value={selection.runId ?? ''} onValueChange={selection.select}>
          <SelectTrigger size="sm" aria-label="Change comparison">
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
        <Text as="p" tone="muted">
          {scopes[0].label}
        </Text>
      )}
      {activeRun && !selection.runId && (
        <Text as="p" tone="muted">
          This run’s workspace snapshot is recorded when it finishes.
        </Text>
      )}
      {diffs.size === 0 && (
        <Text as="p" tone="muted">
          {selection.loadingIndex
            ? 'Loading changes…'
            : 'No workspace changes have been recorded yet.'}
        </Text>
      )}
      {[...diffs].map(([repository, event]) => (
        <RepositoryChanges key={repository} repository={repository}>
          <RepositoryPatch key={event.id} sessionId={sessionId} event={event} />
        </RepositoryChanges>
      ))}
    </Grid>
  )
}
