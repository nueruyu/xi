import { HttpError, type RunApi } from '@xi/api-client'
import {
  mutationOptions,
  queryOptions,
  useMutation,
  useMutationState,
  useIsMutating,
  useQueryClient,
  type Mutation,
  type QueryClient,
} from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import { toRun, toSessionUsage } from '@/application/api-mapping'
import { mergeRunPage, type CachedSession } from '@/application/session-cache'
import { UnconfirmedDelivery } from './delivery-error'
import { queryKeys } from './keys'

async function sendInstruction(
  api: RunApi,
  id: string,
  runId: string | null,
  prompt: string,
  submissionId?: string,
) {
  const body = { prompt, submission_id: submissionId }
  try {
    if (runId !== null) {
      await api.sendFollowUp(id, runId, body)
      return
    }
    const data = await api.sendMessage(id, body)
    if (!data?.run?.id) throw new UnconfirmedDelivery()
  } catch (error) {
    if (
      error instanceof HttpError &&
      error.status < 500 &&
      error.status !== 408 &&
      error.status !== 429
    )
      throw error
    throw new UnconfirmedDelivery()
  }
}

export const runQueries = {
  list: (
    api: Pick<RunApi, 'listSessionRuns'>,
    id: string,
    cached: () => CachedSession | undefined,
  ) =>
    queryOptions({
      queryKey: queryKeys.runs(id),
      queryFn: async () => {
        // Events seen before this request are already committed on the server.
        const snapshot = cached()
        const page = await api.listSessionRuns(id, { after: snapshot?.runUpdateCursor })
        return {
          cursor: snapshot?.liveResumeCursor ?? 0,
          runs: page.runs.map(toRun),
          partial: page.partial === true,
          sessionUsage: toSessionUsage(page.session_usage),
        }
      },
    }),
  sendInstruction: (api: RunApi, id: string) =>
    mutationOptions({
      mutationFn: ({
        draft,
        runId,
      }: {
        draft: { text: string; submissionId: string }
        runId: string | null
      }) => sendInstruction(api, id, runId, draft.text, draft.submissionId),
    }),
  stop: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.stopRun(id, runId) }),
  cancel: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.cancelQueuedRun(id, runId) }),
}

export async function refreshRuns(
  api: Pick<RunApi, 'listSessionRuns'>,
  client: QueryClient,
  id: string,
) {
  const snapshotKey = queryKeys.sessionSnapshot(id)
  if (client.getQueryData<CachedSession>(snapshotKey)?.conversationPage) {
    await client.invalidateQueries({ queryKey: snapshotKey }, { cancelRefetch: false })
    return
  }
  try {
    const page = await client.fetchQuery(
      runQueries.list(api, id, () => client.getQueryData<CachedSession>(snapshotKey)),
    )
    client.setQueryData<CachedSession>(snapshotKey, (current) => mergeRunPage(current, page))
  } catch {
    await client.invalidateQueries({ queryKey: snapshotKey })
  }
}

export function useCancelQueuedRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.cancel(api, id),
    onSettled: () => refreshRuns(api, client, id),
  })
}

export function useStopRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.stop(api, id),
    onSettled: () => refreshRuns(api, client, id),
  })
}

interface InstructionAttempt {
  draft: { text: string; submissionId: string }
  runId: string | null
}

interface DeliveryState {
  submissionId?: string
  sending: boolean
  error?: string
}

export function useInstructionDeliveryQuery(
  sessionId: string,
  submissionId: string | undefined,
  settle: (submissionId: string, outcome: 'delivered' | 'rejected') => void,
) {
  const api = useXiApi().runs
  const client = useQueryClient()
  const mutationKey = queryKeys.instructionDelivery(sessionId)
  const delivery = useMutation({
    mutationKey,
    ...runQueries.sendInstruction(api, sessionId),
    onSuccess: (_, { draft }) => {
      settle(draft.submissionId, 'delivered')
      return refreshRuns(api, client, sessionId)
    },
    onError: (error, { draft, runId }) => {
      if (!(error instanceof UnconfirmedDelivery)) {
        settle(draft.submissionId, 'rejected')
      }
      if (runId !== null) return refreshRuns(api, client, sessionId)
    },
  })
  // The mutation cache outlives a composer instance, including during navigation.
  const attempts = useMutationState<DeliveryState, Mutation<void, Error, InstructionAttempt>>({
    filters: { mutationKey, exact: true },
    select: ({ state }) => ({
      submissionId: state.variables?.draft.submissionId,
      sending: state.status === 'pending',
      error: state.error?.message,
    }),
  })
  return {
    send: delivery.mutate,
    sending: attempts.some((attempt) => attempt.sending),
    error: attempts.filter((attempt) => attempt.submissionId === submissionId).at(-1)?.error,
  }
}

export function useSendingInstruction(sessionId: string) {
  return useIsMutating({ mutationKey: queryKeys.instructionDelivery(sessionId), exact: true }) > 0
}
