import { useQuery } from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { historyQueries } from '@/application/queries'
import { mergeRunHistoryRecords } from '@/application/session-cache'
import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import { reviewChanges, type HistoryRecord } from '@/domain/history'

import { changeScopes } from './change-scopes'

export function useReviewSelection(
  sessionId: string,
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  firstRunNumber: number,
  loadIndex: boolean,
) {
  const [run, select] = useState<string | null>(null)
  const api = useXiApi().history
  const query = useQuery(historyQueries.changeIndex(api, sessionId, loadIndex))
  const changes = useMemo(
    () => reviewChanges(query.data ? mergeRunHistoryRecords(events, query.data.events) : events),
    [events, query.data],
  )
  const diffs = (run && changes.runs.get(run)) || changes.workspace
  const scopes = useMemo(
    () => changeScopes(query.data?.runs ?? runs, changes, query.data ? 1 : firstRunNumber),
    [query.data, runs, changes, firstRunNumber],
  )
  return {
    run,
    select,
    diffs,
    scopes,
    loadingIndex: query.isLoading,
    indexError: query.error,
    retryIndex: () => void query.refetch(),
  }
}
