import type { GenerationPreview, RunStatus } from '@/domain/run'
import {
  displayedToolState,
  isToolActivity,
  toolOutcome,
  type InferenceActivity,
  type RunHistoryRecord,
  type ToolHistoryCounts,
} from '@/domain/history'

const inferenceLabels: Record<InferenceActivity['state'], string> = {
  running: 'Inferring…',
  completed: 'Inference completed',
  failed: 'Inference failed',
  cancelled: 'Inference cancelled',
  interrupted: 'Inference interrupted',
}

export function formatInferenceActivity(inference: InferenceActivity) {
  const { state, startedAt, finishedAt, durationMs } = inference
  const startTime = startedAt === null ? null : new Date(startedAt).toLocaleTimeString()
  const endTime = finishedAt === null ? null : new Date(finishedAt).toLocaleTimeString()
  const duration = durationMs === null ? null : (durationMs / 1000).toFixed(1) + 's'
  return {
    label: [inferenceLabels[state], startTime, duration].filter(Boolean).join(' · '),
    timing: [startTime && `Started ${startTime}`, endTime && `Ended ${endTime}`, duration]
      .filter(Boolean)
      .join(' · '),
  }
}

export function runActivityLabel(
  records: readonly RunHistoryRecord[],
  runStatus: RunStatus,
  archived?: ToolHistoryCounts,
  preview?: GenerationPreview | null,
  inferenceLabel?: string,
) {
  const tools = records.filter(isToolActivity)
  const reasoning = records.filter((event) => event.kind === 'reasoning').length
  const callKinds = new Set(['tool_call', 'tool_reply', 'tool_rejected'])
  const calls = (archived?.calls ?? 0) + tools.filter(({ kind }) => callKinds.has(kind)).length
  const counts = {
    running: 0,
    waiting: 0,
    failed: archived?.failed ?? 0,
    cancelled: archived?.cancelled ?? 0,
    interrupted: archived?.interrupted ?? 0,
  }
  for (const record of tools) {
    const state =
      record.kind === 'tool_call'
        ? displayedToolState(record, runStatus)
        : record.kind === 'tool_rejected'
          ? 'failed'
          : toolOutcome(record)
    if (state === 'stopping') counts.running++
    else if (state && state in counts) counts[state as keyof typeof counts]++
  }
  return [
    inferenceLabel ?? 'Activity',
    ...(reasoning ? [`${reasoning} reasoning ${reasoning === 1 ? 'step' : 'steps'}`] : []),
    ...(calls ? [`${calls} tool ${calls === 1 ? 'call' : 'calls'}`] : []),
    ...Object.entries(counts).flatMap(([status, count]) => (count ? [`${count} ${status}`] : [])),
    ...(preview?.toolName ? [`Preparing ${preview.toolName}`] : []),
    ...(!inferenceLabel && preview?.kind === 'reasoning' ? ['Thinking…'] : []),
  ].join(' · ')
}
