import type { HistoryRecord } from '@/domain/history'
import {
  FileDiffs,
  RetryNotice,
  Grid,
  RepositoryChanges,
  Text,
  Notice,
  PreformattedText,
} from 'coding-agent-ui'
import { useRepositoryPatch, type useWorkspaceChanges } from '@/application/history'

function DeferredPatch({ sessionId, eventId }: { sessionId: string; eventId: number }) {
  const { patch, error, reload } = useRepositoryPatch(sessionId, eventId)
  if (error) return <RetryNotice message={error} label="Retry patch" retry={reload} />
  if (patch === undefined) return <Notice>Loading patch…</Notice>
  return patch ? (
    <FileDiffs patch={patch} />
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
  workspace,
  runId,
  activeRun,
}: {
  sessionId: string
  workspace: ReturnType<typeof useWorkspaceChanges>
  runId: string | null
  activeRun: boolean
}) {
  const diffs = runId ? workspace.changes.runs.get(runId) : workspace.changes.workspace
  return (
    <Grid>
      {workspace.error && (
        <RetryNotice message={workspace.error} label="Retry change list" retry={workspace.reload} />
      )}
      <Text as="p" tone="muted">
        {runId ? 'Changes in this run' : 'Workspace since session start'}
      </Text>
      {activeRun && (
        <Text as="p" tone="muted">
          This run’s workspace snapshot is recorded when it finishes.
        </Text>
      )}
      {!diffs?.size && (
        <Text as="p" tone="muted">
          {workspace.loading
            ? 'Loading changes…'
            : 'No workspace changes have been recorded yet.'}
        </Text>
      )}
      {[...(diffs ?? [])].map(([repository, event]) => (
        <RepositoryChanges key={repository} repository={repository}>
          <RepositoryPatch key={event.id} sessionId={sessionId} event={event} />
        </RepositoryChanges>
      ))}
    </Grid>
  )
}
