import type { FullSessionHistory } from '@/application/read-models'
import type { FollowUp, Run } from '@/domain/run'
import { groupHistoryRecordsForDisplay, type HistoryRecord } from '@/domain/history'

export type ExportToolDetail =
  | { kind: 'process'; exitCode: number; stdout: string; stderr: string }
  | { kind: 'reply'; arguments: string; response: string }

export type SessionExportEntry =
  | { kind: 'follow-up'; input: FollowUp }
  | { kind: 'activity'; event: HistoryRecord; toolDetail?: ExportToolDetail }

export interface SessionExportRun {
  run: Run
  entries: readonly SessionExportEntry[]
}

export interface SessionExportData extends Pick<FullSessionHistory, 'session' | 'sessionUsage'> {
  runs: readonly SessionExportRun[]
}

export function buildSessionExportData({
  session,
  sessionUsage,
  runs,
  events,
}: FullSessionHistory): SessionExportData {
  const byRun = groupHistoryRecordsForDisplay(events)
  return {
    session,
    sessionUsage,
    runs: runs.map((run) => ({ run, entries: runEntries(run, byRun.get(run.id) ?? []) })),
  }
}

function runEntries(run: Run, events: readonly HistoryRecord[]): readonly SessionExportEntry[] {
  const entries: SessionExportEntry[] = []
  const followUps = new Map(run.followUps.map((input) => [input.id, input]))
  let lastAssistantText: string | undefined
  for (const event of events) {
    if (event.kind === 'follow_up_accepted' && event.detail) {
      const input = followUps.get(event.detail)
      if (input) {
        entries.push({ kind: 'follow-up', input })
        followUps.delete(input.id)
        continue
      }
    }
    if (event.kind === 'completed') {
      if (event.finalOutputIds?.length) continue
      if (event.finalOutputIds === undefined && event.text === lastAssistantText) continue
    }
    if (event.kind === 'text') lastAssistantText = event.outputId ? undefined : event.text
    entries.push({ kind: 'activity', event, toolDetail: decodeToolDetail(event) })
  }
  // Older histories may have a follow-up without an acceptance event.
  for (const input of followUps.values()) entries.push({ kind: 'follow-up', input })
  return entries
}

function decodeToolDetail({ kind, detail }: HistoryRecord): ExportToolDetail | undefined {
  if (detail === null || !['tool_result', 'tool_reply', 'tool_rejected'].includes(kind)) return
  // Legacy, truncated and tool-specific payloads fall back to the original detail.
  let value: unknown
  try {
    value = JSON.parse(detail)
  } catch {
    return
  }
  if (value === null || typeof value !== 'object' || Array.isArray(value)) return
  const fields = value as Record<string, unknown>
  const fieldCount = Object.keys(fields).length
  if (kind === 'tool_result') {
    const { exit_code: exitCode, stdout, stderr } = fields
    if (
      fieldCount === 3 &&
      typeof exitCode === 'number' &&
      typeof stdout === 'string' &&
      typeof stderr === 'string'
    )
      return { kind: 'process', exitCode, stdout, stderr }
  } else if (
    fieldCount === 2 &&
    typeof fields.arguments === 'string' &&
    typeof fields.response === 'string'
  ) {
    return { kind: 'reply', arguments: fields.arguments, response: fields.response }
  }
}
