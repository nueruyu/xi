import { useMemo } from 'react'
import { useRunToolHistory } from '@/application/queries'
import {
  buildRunHistories,
  isToolActivity,
  type RunHistory,
  type ToolHistorySummary,
} from '@/domain/history'

export function useRunActivity(
  sessionId: string,
  runId: string,
  records: RunHistory,
  summary: ToolHistorySummary | undefined,
  open: boolean,
) {
  const archive = useRunToolHistory(sessionId, runId, summary, open)
  const entries = useMemo(() => {
    if (!summary) return records
    const archived = archive.data
    const through = summary.throughEventId
    const retained = records.filter((event) => !isToolActivity(event) || event.id > through)
    const combined = [...(archived ?? []), ...retained].sort((a, b) => a.id - b.id)
    return buildRunHistories(combined).get(runId) ?? []
  }, [archive.data, records, runId, summary])
  return {
    entries,
    summary: archive.data ? undefined : summary,
    loading: archive.isFetching,
    error: archive.error?.message,
    reload: () => void archive.refetch(),
  }
}
