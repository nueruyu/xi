import { toolOutcome, type RunHistory, type RunHistoryRecord } from '@/domain/history'
import type { RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ToolStep } from './tool-step'

const activityLabels = new Map([
  ['read_file', ['read', 'reads']],
  ['search_files', ['search', 'searches']],
  ['list_files', ['file listing', 'file listings']],
  ['project_instructions', ['instruction lookup', 'instruction lookups']],
])

interface ReadGroup {
  reads: RunHistoryRecord[]
}

export function groupReadActivity(records: RunHistory) {
  const entries: (RunHistoryRecord | ReadGroup)[] = []
  for (const record of records) {
    if (
      record.kind !== 'tool_call' ||
      !record.toolCallId ||
      !activityLabels.has(record.text) ||
      !record.result ||
      toolOutcome(record.result) !== 'completed'
    ) {
      entries.push(record)
      continue
    }
    const last = entries.at(-1)
    if (last && 'reads' in last) last.reads.push(record)
    else entries.push({ reads: [record] })
  }
  return entries
}

export function ReadActivity({
  reads,
  sessionId,
  status,
}: {
  reads: RunHistoryRecord[]
  sessionId: string
  status: RunStatus
}) {
  const foldout = useHistoryFoldout(`reads-${reads[0].id}`)
  if (reads.length === 1)
    return <ToolStep sessionId={sessionId} call={reads[0]} runStatus={status} />
  const counts = new Map<string, number>()
  for (const read of reads) counts.set(read.text, (counts.get(read.text) ?? 0) + 1)
  const label = [...counts]
    .map(([name, count]) => `${count} ${activityLabels.get(name)![count === 1 ? 0 : 1]}`)
    .join(' · ')
  return (
    <details className="read-activity" {...foldout}>
      <summary>{label}</summary>
      {foldout.open &&
        reads.map((call) => (
          <ToolStep key={call.id} sessionId={sessionId} call={call} runStatus={status} />
        ))}
    </details>
  )
}
