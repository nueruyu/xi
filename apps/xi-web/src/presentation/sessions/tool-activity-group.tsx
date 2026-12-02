import { ChevronRight } from 'lucide-react'
import { processResult } from './tool-activity'
import { toolOutcome, type RunHistory, type RunHistoryRecord } from '@/domain/history'
import type { RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ToolStep } from './tool-step'

const activityLabels = new Map([
  ['shell', ['command', 'commands']],
  ['apply_patch', ['edit', 'edits']],
  ['read_file', ['read', 'reads']],
  ['search_files', ['search', 'searches']],
  ['list_files', ['file listing', 'file listings']],
  ['project_instructions', ['instruction lookup', 'instruction lookups']],
])

interface ToolGroup {
  calls: RunHistoryRecord[]
}

export function groupToolActivity(records: RunHistory) {
  const entries: (RunHistoryRecord | ToolGroup)[] = []
  for (const record of records) {
    if (
      record.kind !== 'tool_call' ||
      !record.toolCallId ||
      !activityLabels.has(record.text) ||
      !record.result ||
      toolOutcome(record.result) !== 'completed' ||
      (record.text === 'shell' && processResult(record.result)?.code !== 0)
    ) {
      entries.push(record)
      continue
    }
    const last = entries.at(-1)
    if (last && 'calls' in last) last.calls.push(record)
    else entries.push({ calls: [record] })
  }
  return entries
}

export function ToolActivityGroup({
  calls,
  sessionId,
  status,
}: {
  calls: RunHistoryRecord[]
  sessionId: string
  status: RunStatus
}) {
  const foldout = useHistoryFoldout(`tools-${calls[0].id}`)
  if (calls.length === 1)
    return <ToolStep sessionId={sessionId} call={calls[0]} runStatus={status} />
  const counts = new Map<string, number>()
  for (const call of calls) counts.set(call.text, (counts.get(call.text) ?? 0) + 1)
  const label = [...counts]
    .map(([name, count]) => `${count} ${activityLabels.get(name)![count === 1 ? 0 : 1]}`)
    .join(' · ')
  return (
    <details className="activity-group" {...foldout}>
      <summary>
        <ChevronRight size={14} />
        {label}
      </summary>
      {foldout.open &&
        calls.map((call) => (
          <ToolStep key={call.id} sessionId={sessionId} call={call} runStatus={status} />
        ))}
    </details>
  )
}
