import { toolOutcome, toolUpdateField } from './history-record'
import type { Run, RunStatus } from '@/domain/run'
import type { HistoryRecord, SessionHistory, ToolOutcome } from './models'

export function isAssistantMessage(event: HistoryRecord) {
  return event.kind === 'text' || (event.kind === 'completed' && event.finalOutputIds === undefined)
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
  final?: boolean
  started?: HistoryRecord
  progress?: HistoryRecord
  result?: HistoryRecord
}

export type RunHistory = readonly RunHistoryRecord[]

export function runAnswer(records: RunHistory): string | undefined {
  const completion = records.find((event) => event.kind === 'completed')
  if (!completion) return undefined
  if (completion.finalOutputIds === undefined)
    return completion.textDeferred ? undefined : completion.text
  const chunks: string[] = []
  for (const id of completion.finalOutputIds) {
    const output = records.find((event) => event.outputId === id)
    if (!output || output.textDeferred) return undefined
    chunks.push(output.text)
  }
  return chunks.length ? chunks.join('\n\n') : undefined
}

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

export function buildRunHistories(history: SessionHistory): ReadonlyMap<string, RunHistory> {
  const historyByRun = new Map<string, RunHistory>()
  for (const [id, group] of groupHistoryRecordsForDisplay(history)) {
    const finalText = new Set(
      group
        .filter((event) => event.kind === 'completed' && event.finalOutputIds === undefined)
        .map((event) => event.text),
    )
    const finalIds = new Set(
      group.flatMap((event) => (event.kind === 'completed' ? (event.finalOutputIds ?? []) : [])),
    )
    const calls = new Map<string, RunHistoryRecord>()
    const records: RunHistoryRecord[] = []
    for (const event of group) {
      if (event.kind === 'text') {
        if (event.outputId) {
          records.push(finalIds.has(event.outputId) ? { ...event, final: true } : event)
          continue
        }
        if (!event.textDeferred && finalText.has(event.text)) continue
      }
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
          call[field] = event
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
