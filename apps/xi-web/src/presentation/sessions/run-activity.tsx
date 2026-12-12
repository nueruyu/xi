import { ActivityEntry, ActivityGroup, Notice, RetryNotice } from 'coding-agent-ui'
import { isInferenceActivity, type RunHistory, type ToolHistoryCounts } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { runActivityLabel } from './tool-activity'

function inferenceActivity(records: RunHistory, status: RunStatus) {
  const started = records.find(({ kind }) => kind === 'inference_started')
  if (!started) return null
  const finished = records.find(({ kind }) => kind === 'inference_finished')
  const running = !finished && (status === 'running' || status === 'stopping')
  const start = Date.parse(started.observedAt ?? '')
  const end = Date.parse(finished?.observedAt ?? '')
  const startTime = Number.isFinite(start) ? new Date(start).toLocaleTimeString() : null
  const endTime = Number.isFinite(end) ? new Date(end).toLocaleTimeString() : null
  const duration = Number.isFinite(end - start)
    ? `${(Math.max(0, end - start) / 1000).toFixed(1)}s`
    : null
  const state = running
    ? 'Inferring…'
    : finished?.text === 'completed'
      ? 'Inference completed'
      : finished?.text === 'failed'
        ? 'Inference failed'
        : finished?.text === 'cancelled'
          ? 'Inference cancelled'
          : 'Inference interrupted'
  return {
    running,
    label: [state, startTime, duration].filter(Boolean).join(' · '),
    timing: [startTime && `Started ${startTime}`, endTime && `Ended ${endTime}`, duration]
      .filter(Boolean)
      .join(' · '),
  }
}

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
  const inference = inferenceActivity(records, status)
  const label = runActivityLabel(records, status, counts, preview, inference?.label)
  let reasoningIndex = 0
  function reasoningRow(text: string) {
    const id = `${groupId}-reasoning-${reasoningIndex++}`
    return <ReasoningActivityRow key={id} disclosureId={id} text={text} />
  }
  const rows = records
    .filter((event) => !isInferenceActivity(event))
    .map((event) => {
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
    <ActivityGroup
      label={label}
      active={inference?.running || preview?.kind === 'reasoning'}
      activeLabel={inference?.running ? 'Inference in progress' : undefined}
      {...foldout}
    >
      {inference?.timing && <ActivityEntry>{inference.timing}</ActivityEntry>}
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
