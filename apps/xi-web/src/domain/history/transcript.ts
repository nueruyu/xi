import type { Run } from '@/domain/run'
import type { Activity } from './models'

export function isAssistantMessage(event: Activity) {
  return event.kind === 'text' || event.kind === 'completed'
}

export function acceptedFollowUp(run: Run, event: Activity) {
  if (event.kind === 'follow_up_accepted')
    return run.followUps.find((input) => input.id === event.detail)
}

export interface TranscriptEntry extends Activity {
  progress?: Activity
  result?: Activity
}

const toolUpdates = new Map<string, 'progress' | 'result'>([
  ['tool_progress', 'progress'],
  ['tool_result', 'result'],
  ['tool_error', 'result'],
])

export function activityByRun(
  events: readonly Activity[],
): ReadonlyMap<string, readonly TranscriptEntry[]> {
  const groups = new Map<string, TranscriptEntry[]>()
  for (const event of events) {
    if (event.kind === 'usage_updated') continue
    const group = groups.get(event.runId)
    if (group) group.push(event)
    else groups.set(event.runId, [event])
  }
  for (const [id, group] of groups) {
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
      const field = toolUpdates.get(event.kind)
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
    groups.set(id, entries)
  }
  return groups
}

export function conversationActivity(
  events: readonly Activity[],
  openedTools: ReadonlyMap<number, readonly Activity[]>,
) {
  const markers = new Map<string, Activity>()
  const transcript: Activity[] = []
  for (const event of events) {
    if (event.kind === 'tool_history') {
      markers.set(event.runId, event)
      for (const step of openedTools.get(event.id) ?? []) transcript.push(step)
    } else transcript.push(event)
  }
  if (openedTools.size) transcript.sort((a, b) => a.id - b.id)
  return { byRun: activityByRun(transcript), markers }
}
