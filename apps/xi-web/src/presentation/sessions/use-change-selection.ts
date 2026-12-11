import { useWorkspaceChanges } from '@/application/history'
import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import type { HistoryRecord } from '@/domain/history'
import { changeScopes } from './change-scopes'

export function useChangeSelection(
  sessionId: string,
  runs: readonly Run[],
  events: readonly HistoryRecord[],
  firstRunNumber: number,
  loadAllChanges: boolean,
) {
  const [runId, select] = useState<string | null>(null)
  const workspace = useWorkspaceChanges(sessionId, runs, events, firstRunNumber, loadAllChanges)
  const { changes } = workspace
  const diffs = (runId && changes.runs.get(runId)) || changes.workspace
  const scopes = useMemo(
    () => changeScopes(workspace.runs, changes, workspace.firstRunNumber),
    [workspace.runs, changes, workspace.firstRunNumber],
  )
  return {
    runId,
    select,
    diffs,
    scopes,
    loadingChanges: workspace.loading,
    changesError: workspace.error,
    retryChanges: workspace.reload,
  }
}
