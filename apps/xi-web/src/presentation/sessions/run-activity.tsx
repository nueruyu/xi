import { ActivityGroup, InferenceGroup, Notice, RetryNotice } from 'coding-agent-ui'
import {
  isInferenceActivity,
  type RunActivityItem,
  type RunActivityGroup,
} from '@/domain/history'
import type { RunStatus } from '@/domain/run'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { inferenceActivityLabel, runActivityLabel } from './run-activity-label'
import { useHistoryFoldout } from './history-foldouts'

interface ActivityActions {
  inspectTool?: (callId: string, executionId: string) => void
  inspectInference?: (modelRequestId: number) => void
}

function ActivityEntries({
  sessionId,
  runId,
  status,
  group,
  activityId,
  actions,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  group: RunActivityGroup
  activityId: number
  actions: ActivityActions
}) {
  const { records, inference, modelRequestId, preview } = group
  let reasoningIndex = 0
  function reasoningRow(text: string) {
    const key = `${runId}-${activityId}-${modelRequestId ?? 'legacy'}-reasoning-${reasoningIndex++}`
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
      onInspect={
        actions.inspectInference && modelRequestId !== undefined
          ? () => actions.inspectInference?.(modelRequestId)
          : undefined
      }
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
  actions,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  activity: RunActivityItem
  archive?: { loading: boolean; error?: string; reload: () => void }
  actions: ActivityActions
}) {
  const { id, groups, records, counts } = activity
  const foldout = useHistoryFoldout(`run-activity-${runId}-${id}`)
  const activityPreview = groups.find((group) => group.preview)?.preview
  const inferences = groups.flatMap(({ inference }) => (inference ? [inference] : []))
  const running = inferences.some(({ state }) => state === 'running')
  const label = runActivityLabel(records, status, counts, activityPreview, inferences)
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
      {groups.map((group) => (
        <ActivityEntries
          key={group.modelRequestId ?? 'legacy'}
          sessionId={sessionId}
          runId={runId}
          status={status}
          group={group}
          activityId={id}
          actions={actions}
        />
      ))}
    </ActivityGroup>
  )
}
