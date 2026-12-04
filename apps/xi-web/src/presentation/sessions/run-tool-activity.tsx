import { ChevronRight } from 'lucide-react'
import { useMemo } from 'react'
import { Button } from 'coding-agent-ui'
import { useRunToolHistory } from '@/application/queries'
import { buildRunHistories, type RunHistory, type ToolHistorySummary } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { toolActivityLabel } from './tool-activity'

export function RunToolActivity({
  sessionId,
  runId,
  status,
  records,
  summary,
  preview,
}: {
  sessionId: string
  runId: string
  status: RunStatus
  records: RunHistory
  summary: ToolHistorySummary | undefined
  preview: GenerationPreview | null
}) {
  const foldout = useHistoryFoldout(`tools-${runId}`)
  const archive = useRunToolHistory(sessionId, runId, summary, foldout.open)
  const entries = useMemo(() => {
    if (!summary) return records
    const archived = archive.data && buildRunHistories(archive.data).get(runId)
    return [...(archived ?? []), ...records.filter((event) => event.id > summary.throughEventId)]
  }, [archive.data, records, runId, summary])
  const label = toolActivityLabel(
    entries,
    status,
    !archive.data ? summary?.counts : undefined,
    preview?.toolName,
  )
  return (
    <details className="run-tool-activity" {...foldout}>
      <summary>
        <ChevronRight size={14} aria-hidden="true" />
        <span>{label}</span>
      </summary>
      {foldout.open && (
        <div className="run-tool-entries">
          {archive.isFetching && <p role="status">Loading tool activity…</p>}
          {archive.error && (
            <div>
              <p role="alert">{archive.error.message}</p>
              <Button size="xs" variant="outline" onClick={() => void archive.refetch()}>
                Retry tool activity
              </Button>
            </div>
          )}
          {entries.map((event) => (
            <ToolActivityRow key={event.id} sessionId={sessionId} event={event} status={status} />
          ))}
          {preview && <StreamingPreview key={preview.toolName} preview={preview} />}
        </div>
      )}
    </details>
  )
}
