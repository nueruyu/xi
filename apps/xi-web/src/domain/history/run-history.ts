import { toolOutcome, toolUpdateField } from './history-record'
import type { Run, RunStatus } from '@/domain/run'
import type { HistoryRecord, SessionHistory, ToolOutcome } from './models'

export function isAssistantMessage(event: HistoryRecord) {
  if (event.kind === 'text') return true
  return event.kind === 'completed' && Boolean(event.text || event.textDeferred)
}

export function isToolActivity(event: HistoryRecord) {
  return event.kind.startsWith('tool_') || event.toolState !== undefined
}

export function isRunActivity(event: HistoryRecord) {
  return event.kind === 'reasoning' || isToolActivity(event)
}

export function isSearchableHistoryRecord(event: HistoryRecord) {
  return isAssistantMessage(event) || event.kind === 'follow_up_accepted'
}

export function acceptedFollowUp(run: Run, event: HistoryRecord) {
  if (event.kind === 'follow_up_accepted')
    return run.followUps.find((input) => input.id === event.detail)
}

export interface RunHistoryRecord extends HistoryRecord {
  started?: HistoryRecord
  progress?: HistoryRecord
  result?: HistoryRecord
  summary?: HistoryRecord
}

export type RunHistory = readonly RunHistoryRecord[]

export type DisplayedToolState = ToolOutcome | 'waiting' | 'running' | 'stopping' | 'unknown'

export function displayedToolState(
  record: RunHistoryRecord,
  runStatus: RunStatus,
): DisplayedToolState {
  const outcome = record.result && toolOutcome(record.result)
  if (outcome) return outcome
  if (runStatus !== 'running' && runStatus !== 'stopping') return 'unknown'
  // A partial or older timeline may not include admission or a terminal event.
  if (!record.started && !record.progress) return 'waiting'
  return runStatus
}

export function groupHistoryRecordsForDisplay(
  history: SessionHistory,
): ReadonlyMap<string, readonly HistoryRecord[]> {
  const groups = new Map<string, HistoryRecord[]>()
  for (const event of history) {
    if (event.kind === 'usage_updated' || event.kind === 'workspace') continue
    const group = groups.get(event.runId)
    if (group) group.push(event)
    else groups.set(event.runId, [event])
  }
  return groups
}

export function toolExecutionDetails(
  call: RunHistoryRecord,
  events: SessionHistory,
): RunHistoryRecord {
  const result = { ...call }
  for (const event of events) {
    if (
      event.runId !== call.runId ||
      event.toolCallId !== call.toolCallId ||
      event.text !== call.text
    )
      continue
    const field = toolUpdateField(event)
    if (field) {
      const previous = result[field]
      if (!previous || previous.id < event.id) result[field] = event
    }
  }
  return result
}

export function buildRunHistories(history: SessionHistory): ReadonlyMap<string, RunHistory> {
  const historyByRun = new Map<string, RunHistory>()
  for (const [id, group] of groupHistoryRecordsForDisplay(history)) {
    const legacyTexts = group.filter((event) => event.kind === 'completed' && event.text)
    const duplicateTexts = new Set(legacyTexts.map((event) => event.text))
    const calls = new Map<string, RunHistoryRecord>()
    const records: RunHistoryRecord[] = []
    for (const event of group) {
      if (
        event.kind === 'text' &&
        !event.outputId &&
        !event.textDeferred &&
        duplicateTexts.has(event.text)
      )
        continue
      const callId = event.toolCallId
      if (callId && event.kind === 'tool_call') {
        const call = { ...event }
        calls.set(callId, call)
        records.push(call)
        continue
      }
      const field = toolUpdateField(event)
      if (callId && field) {
        const call = calls.get(callId)
        if (call?.text === event.text) {
          const previous = call[field]
          if (!previous || previous.id < event.id) call[field] = event
          continue
        }
        if (field === 'progress') continue
      }
      records.push(event)
    }
    historyByRun.set(id, records)
  }
  return historyByRun
}
