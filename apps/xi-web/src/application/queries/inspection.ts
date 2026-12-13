import {
  skipToken,
  useQuery,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { toRun } from '@/application/api-mapping'
import { toolExecutionInspection } from '@/application/read-models'
import { queryKeys } from './keys'
import { reconcileLatestRunPage, type CachedSession } from '@/application/session-cache'
import { historyQueries } from './history'
import { readRunPage } from './history-reads'
import { inferenceActivity } from '@/domain/history'
import type { RunPage } from '@/application/read-models'
import type { Run, SessionUsage } from '@/domain/run'
import type { ApiSchemas } from '@xi/api-client'

export function useSessionSummaryQuery(id: string, enabled: boolean) {
  const api = useXiApi().sessions
  return useQuery({
    queryKey: queryKeys.sessionSummary(id),
    queryFn: () => api.getSessionSummary(id),
    enabled,
  })
}

type RunInspection = { run: Run; summary: ApiSchemas['RunSummaryDTO'] | null }

export function useRunInspectionQuery<T>(
  id: string,
  runId: string,
  select: (data: RunInspection) => T,
) {
  const api = useXiApi().runs
  return useQuery({
    queryKey: queryKeys.runInspection(id, runId),
    queryFn: async () => {
      const dto = await api.getSessionRun(id, runId)
      return { run: toRun(dto), summary: dto.summary ?? null }
    },
    select,
  })
}

function findInference(
  page: Pick<RunPage, 'runs' | 'events'> | undefined,
  runId: string,
  activityId: number,
) {
  const run = page?.runs.find((run) => run.id === runId)
  if (!page || !run) return null
  return inferenceActivity(
    page.events.filter((event) => event.runId === runId && event.activityId === activityId),
    run.status,
  )
}

export function useInferenceInspectionQuery(id: string, runId: string, activityId: number) {
  const api = useXiApi().history
  const client = useQueryClient()
  return useQuery({
    queryKey: queryKeys.inferenceInspection(id, runId, activityId),
    queryFn: async () =>
      findInference(await readRunPage(api, id, { direction: 'at', anchor: runId }), runId, activityId),
    initialData: () => {
      const recorded = findInference(
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
        runId,
        activityId,
      )
      return recorded?.finishedAt !== null && recorded?.finishedAt !== undefined
        ? recorded
        : undefined
    },
    staleTime: Infinity,
    gcTime: 0,
  })
}

export function useToolExecutionInspectionQuery(
  id: string,
  target: { runId: string; callId: string; executionId: string } | null,
) {
  const api = useXiApi().history
  return useQuery({
    queryKey: target
      ? queryKeys.toolInspection(id, target.runId, target.callId, target.executionId)
      : [...queryKeys.toolInspections(id), 'none'],
    queryFn: target
      ? async () => {
          const response = await api.getToolExecution(id, target.executionId)
          return toolExecutionInspection(response)
        }
      : skipToken,
    staleTime: Infinity,
    gcTime: 0,
  })
}

export function useSessionUsageQuery(id: string) {
  const history = useXiApi().history
  const client = useQueryClient()
  return useQuery({
    ...historyQueries.initialSnapshot(history, id, (snapshot) =>
      reconcileLatestRunPage(
        snapshot,
        client.getQueryData<CachedSession>(queryKeys.sessionSnapshot(id)),
      ),
    ),
    enabled: false,
    select: (snapshot): SessionUsage | undefined => snapshot.sessionUsage,
  })
}

async function invalidateRead(client: QueryClient, queryKey: QueryKey) {
  // Discard a read that started before the notified commit, including its initial fetch.
  await client.cancelQueries({ queryKey })
  await client.invalidateQueries({ queryKey })
}

export function invalidateSessionChanges(client: QueryClient, id: string) {
  return invalidateRead(client, queryKeys.sessionChanges(id))
}

export function invalidateInferenceInspection(client: QueryClient, id: string, runId?: string) {
  return invalidateRead(client, queryKeys.inferenceInspections(id, runId))
}

export function invalidateToolInspection(
  client: QueryClient,
  id: string,
  runId?: string,
  callId?: string,
) {
  return invalidateRead(client, queryKeys.toolInspections(id, runId, callId))
}

export async function invalidateInspection(client: QueryClient, id: string, runId?: string | null) {
  const keys =
    runId === undefined
      ? [
          queryKeys.sessionSummary(id),
          queryKeys.runInspections(id),
          queryKeys.sessionChanges(id),
          queryKeys.toolInspections(id),
          queryKeys.inferenceInspections(id),
        ]
      : [runId === null ? queryKeys.sessionSummary(id) : queryKeys.runInspection(id, runId)]
  await Promise.all(keys.map((queryKey) => invalidateRead(client, queryKey)))
}
