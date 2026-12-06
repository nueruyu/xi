import { useMemo } from 'react'
import { useChangeIndex } from '@/application/queries'
import { mergeRunHistoryRecords } from '@/application/session-cache'
import { collectChanges, type HistoryRecord } from '@/domain/history'
import type { Run } from '@/domain/run'

export function useWorkspaceChanges(
  sessionId: string,
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  firstRunNumber: number,
  loadIndex: boolean,
) {
  const query = useChangeIndex(sessionId, loadIndex)
  const changes = useMemo(
    () => collectChanges(query.data ? mergeRunHistoryRecords(events, query.data.events) : events),
    [events, query.data],
  )
  return {
    changes,
    runs: query.data?.runs ?? runs,
    firstRunNumber: query.data ? 1 : firstRunNumber,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
