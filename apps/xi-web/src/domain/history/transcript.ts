import { toolOutcome, toolUpdateField } from './activity'
import type { Run, RunStatus } from '@/domain/run'
import type { Activity, ToolHistorySummary, ToolOutcome } from './models'

export function isAssistantMessage(event: Activity) {
  return event.kind === 'text' || event.kind === 'completed'
}

export function isSearchableActivity(event: Activity) {
  return isAssistantMessage(event) || event.kind === 'follow_up_accepted'
}

export function acceptedFollowUp(run: Run, event: Activity) {
  if (event.kind === 'follow_up_accepted')
    return run.followUps.find((input) => input.id === event.detail)
}

export interface TranscriptEntry extends Activity {
  started?: Activity
  progress?: Activity
  result?: Activity
}

export type TranscriptToolState = ToolOutcome | 'waiting' | 'running' | 'stopping' | 'unknown'

export function transcriptToolState(
  entry: TranscriptEntry,
  runStatus: RunStatus,
): TranscriptToolState {
  const outcome = entry.result && toolOutcome(entry.result)
  if (outcome) return outcome
  if (runStatus !== 'running' && runStatus !== 'stopping') return 'unknown'
  // A partial or older timeline may not include admission or a terminal event.
  if (!entry.started && !entry.progress) return 'waiting'
  return runStatus
}

export function transcriptEventsByRun(
  events: readonly Activity[],
): ReadonlyMap<string, readonly Activity[]> {
  const groups = new Map<string, Activity[]>()
  for (const event of events) {
    if (event.kind === 'usage_updated') continue
    const group = groups.get(event.runId)
    if (group) group.push(event)
    else groups.set(event.runId, [event])
  }
  return groups
}

export function activityByRun(
  events: readonly Activity[],
): ReadonlyMap<string, readonly TranscriptEntry[]> {
  const transcript = new Map<string, TranscriptEntry[]>()
  for (const [id, group] of transcriptEventsByRun(events)) {
    const finalText = new Set(
      group.filter((event) => event.kind === 'completed').map((event) => event.text),
    )
    const calls = new Map<string, TranscriptEntry>()
    const entries: TranscriptEntry[] = []
    for (const event of group) {
      if (event.kind === 'text' && !event.textDeferred && finalText.has(event.text)) continue
      const callId = event.toolCallId
      if (callId && event.kind === 'tool_call') {
        const call = { ...event }
        calls.set(callId, call)
        entries.push(call)
        continue
      }
      const field = toolUpdateField(event)
      if (callId && field) {
        const call = calls.get(callId)
        if (call?.text === event.text) {
          call[field] = event
          continue
        }
        if (field === 'progress') continue
      }
      entries.push(event)
    }
    transcript.set(id, entries)
  }
  return transcript
}

export function conversationActivity(
  events: readonly Activity[],
  toolHistorySummaries: readonly ToolHistorySummary[],
  expandedToolGroupsByRunId: ReadonlyMap<string, readonly Activity[]>,
) {
  const toolHistoryByRun = new Map(toolHistorySummaries.map((summary) => [summary.runId, summary]))
  const expandedEvents = toolHistorySummaries.flatMap(
    ({ runId }) => expandedToolGroupsByRunId.get(runId) ?? [],
  )
  const transcript = expandedEvents.length
    ? [...events, ...expandedEvents].sort((a, b) => a.id - b.id)
    : events
  return { byRun: activityByRun(transcript), toolHistoryByRun }
}
