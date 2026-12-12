import { HttpError, type RunApi } from '@xi/api-client'
import {
  mutationOptions,
  useMutation,
  useMutationState,
  useIsMutating,
  useQuery,
  useQueryClient,
  type Mutation,
  type QueryClient,
} from '@tanstack/react-query'
import { useXiApi } from '@/application/api-context'
import type { ModelProfile } from '@/domain/run'
import { UnconfirmedDelivery } from './delivery-error'
import { queryKeys } from './keys'

export function useModelProfilesQuery() {
  const { runs } = useXiApi()
  const { data, isError, isFetching, refetch } = useQuery({
    queryKey: queryKeys.modelProfiles,
    queryFn: async () => {
      const profiles = await runs.listModelProfiles()
      return profiles.map(({ profile, model, reasoning_effort }) => ({
        profile,
        model,
        reasoningEffort: reasoning_effort,
      }))
    },
  })
  return { profiles: data, failed: isError, loading: isFetching, retry: () => void refetch() }
}

async function sendInstruction(
  api: RunApi,
  id: string,
  { draft, runId, modelProfile }: InstructionAttempt,
) {
  const body = { prompt: draft.text, submission_id: draft.submissionId }
  try {
    if (runId !== null) {
      await api.sendFollowUp(id, runId, body)
      return
    }
    const data = await api.sendMessage(id, { ...body, model_profile: modelProfile })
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
  sendInstruction: (api: RunApi, id: string) =>
    mutationOptions({
      mutationFn: (attempt: InstructionAttempt) => sendInstruction(api, id, attempt),
    }),
  stop: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.stopRun(id, runId) }),
  cancel: (api: RunApi, id: string) =>
    mutationOptions({ mutationFn: (runId: string) => api.cancelQueuedRun(id, runId) }),
}

export async function refreshRunPage(client: QueryClient, id: string) {
  await client.invalidateQueries(
    { queryKey: queryKeys.sessionSnapshot(id) },
    { cancelRefetch: false },
  )
}

export function useCancelQueuedRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.cancel(api, id),
    onSettled: () => refreshRunPage(client, id),
  })
}

export function useStopRun(id: string) {
  const api = useXiApi().runs
  const client = useQueryClient()
  return useMutation({
    ...runQueries.stop(api, id),
    onSettled: () => refreshRunPage(client, id),
  })
}

interface InstructionAttempt {
  draft: { text: string; submissionId: string }
  runId: string | null
  modelProfile: ModelProfile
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
      return refreshRunPage(client, sessionId)
    },
    onError: (error, { draft, runId }) => {
      if (!(error instanceof UnconfirmedDelivery)) {
        settle(draft.submissionId, 'rejected')
      }
      if (runId !== null) return refreshRunPage(client, sessionId)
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
