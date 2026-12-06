import { ActivityGroup, Notice, RetryNotice } from 'coding-agent-ui'
import { useRunActivity } from '@/application/history'
import type { RunHistory, ToolHistorySummary } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { runActivityLabel } from './tool-activity'

export function RunActivity({
  sessionId,
  runId,
  status,
  records,
  summary,
  preview,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  records: RunHistory
  summary: ToolHistorySummary | undefined
  preview: GenerationPreview | null
}) {
  const foldout = useHistoryFoldout(`run-${runId}`)
  const { entries, counts, loading, error, reload } = useRunActivity(
    sessionId, runId, records, summary, foldout.open,
  )
  const label = runActivityLabel(entries, status, counts, preview)
  return (
    <>
      <ActivityGroup label={label} {...foldout}>
        {loading && <Notice>Loading tool activity…</Notice>}
        {error && (
          <RetryNotice
            message={error}
            size="xs"
            label="Retry tool activity"
            retry={reload}
          />
        )}
        {entries.map((event) =>
          event.kind === 'reasoning' ? (
            <ReasoningActivityRow key={event.id} event={event} />
          ) : (
            <ToolActivityRow key={event.id} sessionId={sessionId} event={event} status={status} />
          ),
        )}
        {preview && <StreamingPreview key={preview.kind} preview={preview} />}
      </ActivityGroup>
      {!foldout.open && preview?.kind === 'reasoning' && (
        <StreamingPreview key={preview.kind} preview={preview} />
      )}
    </>
  )
}
