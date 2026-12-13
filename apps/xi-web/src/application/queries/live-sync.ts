import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { useXiApi } from '@/application/api-context'
import { queryKeys } from './keys'
import { historyQueries } from './history'
import { readLiveCatchUpPage } from './history-reads'
import { refreshRunPage } from './run'
import {
  invalidateInspection,
  invalidateInferenceInspection,
  invalidateSessionChanges,
  invalidateToolInspection,
} from './inspection'
import { releaseHistoryDetails } from './release-history-details'

import {
  receiveLiveHistory,
  receiveGenerationPreview,
  reconcileLatestRunPage,
  type CachedSession,
} from '@/application/session-cache'
import type { LiveHistoryBatch } from '@/application/read-models'
import { isRunChange, isWorkspaceChange, toolOutcome, type HistoryRecord } from '@/domain/history'
import type { GenerationPreview } from '@/domain/run'

const disconnectedSnapshotPollMs = 2000

const runTransitions = new Set([
  'queued',
  'started',
  'usage_updated',
  'stopping',
  'stopped',
  'cancelled',
  'completed',
  'failed',
  'interrupted',
  'follow_up_accepted',
  'follow_up_delivered',
])

const inferenceInspectionChanges = new Set([
  'completed',
  'failed',
  'stopped',
  'interrupted',
  'cancelled',
])

function updatesToolInspection(event: HistoryRecord) {
  return (
    event.toolCallId &&
    (event.kind === 'tool_started' ||
      event.kind === 'tool_execution_summarized' ||
      toolOutcome(event) !== undefined)
  )
}

export async function catchUpHistory(
  client: QueryClient,
  id: string,
  serverCursor: number,
  signal: AbortSignal,
  {
    readPage,
    refreshRuns,
  }: {
    readPage: (after: number) => Promise<LiveHistoryBatch | null>
    refreshRuns: () => Promise<void>
  },
) {
  const key = queryKeys.sessionSnapshot(id)
  const after = client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0
  let cursor = after
  const changedRuns = new Set<string>()
  const changedToolRuns = new Set<string>()
  const changedInferenceRuns = new Set<string>()
  const finishedRequests = new Map<number, string>()
  let incomplete = false
  let changesUpdated = false
  try {
    while (!signal.aborted && cursor < serverCursor) {
      const page = await readPage(cursor)
      if (signal.aborted) break
      if (page === null) {
        await client.invalidateQueries({ queryKey: key })
        changesUpdated = true
        incomplete = true
        break
      }
      const next = page.receivedThrough
      if (next <= cursor) break
      cursor = next
      for (const event of page.events) {
        if (runTransitions.has(event.kind)) changedRuns.add(event.runId)
        if (updatesToolInspection(event)) changedToolRuns.add(event.runId)
        if (inferenceInspectionChanges.has(event.kind)) changedInferenceRuns.add(event.runId)
        if (event.kind === 'inference_finished' && event.modelRequestId !== undefined)
          finishedRequests.set(event.modelRequestId, event.runId)
        changesUpdated ||= isWorkspaceChange(event) || isRunChange(event)
      }
      client.setQueryData<CachedSession>(key, (data) => data && receiveLiveHistory(data, page))
    }
  } finally {
    if (!signal.aborted)
      await Promise.all([
        ...(changedRuns.size ? [refreshRuns()] : []),
        ...[...changedRuns].map((runId) => invalidateInspection(client, id, runId)),
        ...(changesUpdated ? [invalidateSessionChanges(client, id)] : []),
        ...(incomplete
          ? [invalidateInferenceInspection(client, id)]
          : [
              ...[...changedInferenceRuns].map((runId) =>
                invalidateInferenceInspection(client, id, runId),
              ),
              ...[...finishedRequests]
                .filter(([, runId]) => !changedInferenceRuns.has(runId))
                .map(([requestId, runId]) =>
                  invalidateInferenceInspection(client, id, runId, requestId),
                ),
            ]),
        ...(incomplete
          ? [invalidateToolInspection(client, id)]
          : [...changedToolRuns].map((runId) => invalidateToolInspection(client, id, runId))),
      ])
  }
  return { after, cursor }
}

export function useLiveHistorySnapshot(id: string, pollWhileDisconnected: boolean) {
  const history = useXiApi().history
  const client = useQueryClient()
  return useQuery({
    ...historyQueries.initialSnapshot(history, id, (snapshot) =>
      reconcileLatestRunPage(
        snapshot,
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
      ),
    ),
    refetchInterval: pollWhileDisconnected ? disconnectedSnapshotPollMs : false,
  })
}

export function useLiveHistoryCache(id: string) {
  const { history } = useXiApi()
  const client = useQueryClient()
  const release = useCallback(
    (previous?: CachedSession, next?: CachedSession) =>
      releaseHistoryDetails(client, id, previous, next),
    [client, id],
  )
  return useMemo(() => {
    const key = queryKeys.sessionSnapshot(id)
    const refresh = () => refreshRunPage(client, id)
    return {
      resumeCursor: () => client.getQueryData<CachedSession>(key)?.liveResumeCursor ?? 0,
      setPreview(preview: GenerationPreview | null) {
        client.setQueryData<CachedSession>(
          key,
          (data) => data && receiveGenerationPreview(data, preview),
        )
      },
      receive(event: HistoryRecord) {
        client.setQueryData<CachedSession>(
          key,
          (data) =>
            data && receiveLiveHistory(data, { events: [event], receivedThrough: event.id }),
        )
        const changed = runTransitions.has(event.kind)
        if (changed) void invalidateInspection(client, id, event.runId)
        if (inferenceInspectionChanges.has(event.kind))
          void invalidateInferenceInspection(client, id, event.runId)
        else if (event.kind === 'inference_finished' && event.modelRequestId !== undefined)
          void invalidateInferenceInspection(client, id, event.runId, event.modelRequestId)
        if (updatesToolInspection(event) && event.toolCallId)
          void invalidateToolInspection(client, id, event.runId, event.toolCallId)
        if (isWorkspaceChange(event) || isRunChange(event))
          void invalidateSessionChanges(client, id)
        return changed
      },
      refresh,
      summaryUpdated: (runId: string | null) => void invalidateInspection(client, id, runId),
      revalidateInspection: () => void invalidateInspection(client, id),
      catchUp: (serverCursor: number, signal: AbortSignal) =>
        catchUpHistory(client, id, serverCursor, signal, {
          readPage: (after) => readLiveCatchUpPage(history, id, after),
          refreshRuns: refresh,
        }),
      release,
    }
  }, [client, history, id, release])
}

export function useLiveHistoryCatchUp(
  id: string,
  enabled: boolean,
  load: (signal: AbortSignal) => Promise<number>,
) {
  return useQuery({ ...historyQueries.catchUp(id, load), enabled })
}
