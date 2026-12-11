import { useMemo } from 'react'
import { useSessionChangesQuery } from '@/application/queries'
import { mergeRunHistoryRecords } from '@/application/session-cache'
import { collectChanges, type HistoryRecord } from '@/domain/history'

export function useWorkspaceChanges(
  sessionId: string,
  events: readonly HistoryRecord[],
  loadAllChanges: boolean,
) {
  const query = useSessionChangesQuery(sessionId, loadAllChanges)
  const changes = useMemo(
    () => collectChanges(query.data ? mergeRunHistoryRecords(events, query.data.events) : events),
    [events, query.data],
  )
  return {
    changes,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
