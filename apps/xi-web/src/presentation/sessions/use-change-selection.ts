import { useChangeIndex } from '@/application/queries'
import { mergeRunHistoryRecords } from '@/application/session-cache'
import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import { collectChanges, type HistoryRecord } from '@/domain/history'

import { changeScopes } from './change-scopes'

export function useChangeSelection(
  sessionId: string,
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  firstRunNumber: number,
  loadIndex: boolean,
) {
  const [runId, select] = useState<string | null>(null)
  const query = useChangeIndex(sessionId, loadIndex)
  const changes = useMemo(
    () => collectChanges(query.data ? mergeRunHistoryRecords(events, query.data.events) : events),
    [events, query.data],
  )
  const diffs = (runId && changes.runs.get(runId)) || changes.workspace
  const scopes = useMemo(
    () => changeScopes(query.data?.runs ?? runs, changes, query.data ? 1 : firstRunNumber),
    [query.data, runs, changes, firstRunNumber],
  )
  return {
    runId,
    select,
    diffs,
    scopes,
    loadingIndex: query.isLoading,
    indexError: query.error,
    retryIndex: () => void query.refetch(),
  }
}
