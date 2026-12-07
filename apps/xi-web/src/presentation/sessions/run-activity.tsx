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
    sessionId,
    runId,
    records,
    summary,
    foldout.open,
  )
  const label = runActivityLabel(entries, status, counts, preview)
  let reasoningIndex = 0
  function reasoningRow(text: string) {
    const id = `${runId}-reasoning-${reasoningIndex++}`
    return <ReasoningActivityRow key={id} disclosureId={id} text={text} />
  }
  const rows = entries.map((event) =>
    event.kind === 'reasoning' ? (
      reasoningRow(event.text)
    ) : (
      <ToolActivityRow key={event.id} sessionId={sessionId} event={event} status={status} />
    ),
  )
  if (preview?.kind === 'reasoning') rows.push(reasoningRow(preview.text))
  else if (preview) rows.push(<StreamingPreview key={preview.kind} preview={preview} />)
  return (
    <ActivityGroup label={label} active={preview?.kind === 'reasoning'} {...foldout}>
      {loading && <Notice>Loading tool activity…</Notice>}
      {error && (
        <RetryNotice message={error} size="xs" label="Retry tool activity" retry={reload} />
      )}
      {rows}
    </ActivityGroup>
  )
}
