import { ActivityGroup, InferenceGroup, Notice, RetryNotice } from 'coding-agent-ui'
import {
  inferenceActivity,
  isInferenceActivity,
  type RunActivityItem,
  type RunActivitySegment,
} from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import {
  archivedActivityCounts,
  inferenceActivityLabel,
  runActivityLabel,
} from './run-activity-label'
import { useHistoryFoldout } from './history-foldouts'

interface ActivityActions {
  inspectTool?: (callId: string, executionId: string) => void
  inspectInference?: (activityId: number) => void
}

function ActivitySegment({
  sessionId,
  runId,
  status,
  segment,
  preview,
  actions,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  segment: RunActivitySegment
  preview: GenerationPreview | null
  actions: ActivityActions
}) {
  const { id, records } = segment
  const inference = inferenceActivity(records, status)
  let reasoningIndex = 0
  function reasoningRow(text: string) {
    const key = `${runId}-${id}-reasoning-${reasoningIndex++}`
    return <ReasoningActivityRow key={key} disclosureId={key} text={text} />
  }
  const rows = records
    .filter((event) => !isInferenceActivity(event))
    .map((event) => {
      if (event.kind === 'reasoning') return reasoningRow(event.text)
      const { toolCallId, toolExecutionId } = event
      return (
        <ToolActivityRow
          key={event.id}
          sessionId={sessionId}
          event={event}
          status={status}
          onInspect={
            actions.inspectTool && toolCallId && toolExecutionId
              ? () => actions.inspectTool?.(toolCallId, toolExecutionId)
              : undefined
          }
        />
      )
    })
  if (preview?.kind === 'reasoning') rows.push(reasoningRow(preview.text))
  else if (preview) rows.push(<StreamingPreview key={preview.kind} preview={preview} />)
  if (!inference) return <>{rows}</>
  return (
    <InferenceGroup
      label={inferenceActivityLabel(inference.state)}
      active={inference.state === 'running'}
      onInspect={actions.inspectInference ? () => actions.inspectInference?.(id) : undefined}
    >
      {rows}
    </InferenceGroup>
  )
}

export function RunActivity({
  sessionId,
  runId,
  status,
  activity,
  archive,
  preview,
  previewActivityId,
  actions,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  activity: RunActivityItem
  archive?: { loading: boolean; error?: string; reload: () => void }
  preview: GenerationPreview | null
  previewActivityId: number | null
  actions: ActivityActions
}) {
  const { id, segments } = activity
  const foldout = useHistoryFoldout(`run-activity-${runId}-${id}`)
  const records = segments.flatMap((segment) => segment.records)
  const hasPreview = segments.some((segment) => segment.id === previewActivityId)
  const activityPreview = hasPreview ? preview : null
  const running = segments.some(
    (segment) => inferenceActivity(segment.records, status)?.state === 'running',
  )
  const label = runActivityLabel(records, status, archivedActivityCounts(segments), activityPreview)
  return (
    <ActivityGroup
      label={label}
      active={running || activityPreview?.kind === 'reasoning'}
      activeLabel={running ? 'Activity in progress' : undefined}
      {...foldout}
    >
      {archive?.loading && <Notice>Loading tool activity…</Notice>}
      {archive?.error && (
        <RetryNotice
          message={archive.error}
          size="xs"
          label="Retry tool activity"
          retry={archive.reload}
        />
      )}
      {segments.map((segment) => (
        <ActivitySegment
          key={segment.id}
          sessionId={sessionId}
          runId={runId}
          status={status}
          segment={segment}
          preview={segment.id === previewActivityId ? preview : null}
          actions={actions}
        />
      ))}
    </ActivityGroup>
  )
}
