import type { GenerationPreview, RunStatus } from '@/domain/run'
import {
  displayedToolState,
  isToolActivity,
  toolOutcome,
  type InferenceActivity,
  type RunActivitySegment,
  type RunHistoryRecord,
  type ToolHistoryCounts,
} from '@/domain/history'

const inferenceLabels: Record<InferenceActivity['state'], string | undefined> = {
  running: 'Inferring…',
  completed: undefined,
  failed: 'Inference failed',
  cancelled: 'Inference cancelled',
  interrupted: 'Inference interrupted',
}

export function inferenceActivityLabel(state: InferenceActivity['state']) {
  return inferenceLabels[state]
}

export function archivedActivityCounts(segments: readonly RunActivitySegment[]): ToolHistoryCounts {
  const total = { calls: 0, failed: 0, cancelled: 0, interrupted: 0 }
  for (const { counts } of segments) {
    if (!counts) continue
    total.calls += counts.calls
    total.failed += counts.failed
    total.cancelled += counts.cancelled
    total.interrupted += counts.interrupted
  }
  return total
}

export function runActivityLabel(
  records: readonly RunHistoryRecord[],
  runStatus: RunStatus,
  archived?: ToolHistoryCounts,
  preview?: GenerationPreview | null,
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
    'Activity',
    ...(reasoning ? [`${reasoning} reasoning ${reasoning === 1 ? 'step' : 'steps'}`] : []),
    ...(calls ? [`${calls} tool ${calls === 1 ? 'call' : 'calls'}`] : []),
    ...Object.entries(counts).flatMap(([status, count]) => (count ? [`${count} ${status}`] : [])),
    ...(preview?.toolName ? [`Preparing ${preview.toolName}`] : []),
    ...(preview?.kind === 'reasoning' ? ['Thinking…'] : []),
  ].join(' · ')
}
