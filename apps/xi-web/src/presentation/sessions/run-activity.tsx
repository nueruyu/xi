import { ActivityGroup, Notice, RetryNotice } from 'coding-agent-ui'
import type { RunHistory, ToolHistoryCounts } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { runActivityLabel } from './tool-activity'

export function RunActivity({
  sessionId,
  runId,
  status,
  activityId,
  records,
  counts,
  archive,
  preview,
  onInspectTool,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  activityId: number
  records: RunHistory
  counts?: ToolHistoryCounts
  archive?: { loading: boolean; error?: string; reload: () => void }
  preview: GenerationPreview | null
  onInspectTool?: (callId: string, executionId: string) => void
}) {
  const groupId = `${runId}-${activityId}`
  const foldout = useHistoryFoldout(`run-activity-${groupId}`)
  const label = runActivityLabel(records, status, counts, preview)
  let reasoningIndex = 0
  function reasoningRow(text: string) {
    const id = `${groupId}-reasoning-${reasoningIndex++}`
    return <ReasoningActivityRow key={id} disclosureId={id} text={text} />
  }
  const rows = records.map((event) => {
    if (event.kind === 'reasoning') return reasoningRow(event.text)
    const callId = event.toolCallId
    const executionId = event.toolExecutionId
    return (
      <ToolActivityRow
        key={event.id}
        sessionId={sessionId}
        event={event}
        status={status}
        onInspect={
          onInspectTool && callId && executionId
            ? () => onInspectTool(callId, executionId)
            : undefined
        }
      />
    )
  })
  if (preview?.kind === 'reasoning') rows.push(reasoningRow(preview.text))
  else if (preview) rows.push(<StreamingPreview key={preview.kind} preview={preview} />)
  return (
    <ActivityGroup label={label} active={preview?.kind === 'reasoning'} {...foldout}>
      {archive?.loading && <Notice>Loading tool activity…</Notice>}
      {archive?.error && (
        <RetryNotice
          message={archive.error}
          size="xs"
          label="Retry tool activity"
          retry={archive.reload}
        />
      )}
      {rows}
    </ActivityGroup>
  )
}
