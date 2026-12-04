import { ChevronRight } from 'lucide-react'
import { useMemo } from 'react'
import { Button } from 'coding-agent-ui'
import { useRunToolHistory } from '@/application/queries'
import { buildRunHistories, type RunHistory, type ToolHistorySummary } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { useHistoryFoldout } from './history-foldouts'
import { ReasoningActivityRow, ToolActivityRow } from './history-record-row'
import { StreamingPreview } from './streaming-preview'
import { runActivityLabel } from './tool-activity'

export function RunActivity({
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
  const foldout = useHistoryFoldout(`run-${runId}`)
  const archive = useRunToolHistory(sessionId, runId, summary, foldout.open)
  const entries = useMemo(() => {
    if (!summary) return records
    const archived = archive.data && buildRunHistories(archive.data).get(runId)
    const through = summary.throughEventId
    const retained = records.filter((event) => event.kind === 'reasoning' || event.id > through)
    return [...(archived ?? []), ...retained].sort((a, b) => a.id - b.id)
  }, [archive.data, records, runId, summary])
  const counts = archive.data ? undefined : summary?.counts
  const label = runActivityLabel(entries, status, counts, preview)
  return (
    <>
      <details className="run-activity" {...foldout}>
        <summary>
          <ChevronRight size={14} aria-hidden="true" />
          <span>{label}</span>
        </summary>
        {foldout.open && (
          <div className="run-activity-entries">
            {archive.isFetching && <p role="status">Loading tool activity…</p>}
            {archive.error && (
              <div>
                <p role="alert">{archive.error.message}</p>
                <Button size="xs" variant="outline" onClick={() => void archive.refetch()}>
                  Retry tool activity
                </Button>
              </div>
            )}
            {entries.map((event) =>
              event.kind === 'reasoning' ? (
                <ReasoningActivityRow key={event.id} event={event} />
              ) : (
                <ToolActivityRow
                  key={event.id}
                  sessionId={sessionId}
                  event={event}
                  status={status}
                />
              ),
            )}
            {preview && <StreamingPreview key={preview.kind} preview={preview} />}
          </div>
        )}
      </details>
      {!foldout.open && preview?.kind === 'reasoning' && (
        <StreamingPreview key={preview.kind} preview={preview} />
      )}
    </>
  )
}
