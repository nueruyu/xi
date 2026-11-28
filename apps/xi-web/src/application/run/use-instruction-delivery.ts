import { useMutation, useMutationState, useQueryClient, type Mutation } from '@tanstack/react-query'
import { settleDraft } from './draft'
import type { InstructionDraft } from './instruction-draft'
import { UnconfirmedDelivery } from './delivery-error'
import { useRunGateway } from '@/application/gateway-context'
import { refreshRuns } from '@/application/session-cache'

interface InstructionAttempt {
  draft: InstructionDraft
  runId: string | null
}

interface DeliveryState {
  submissionId?: string
  sending: boolean
  error?: string
}

export function useInstructionDelivery(sessionId: string, submissionId?: string) {
  const gateway = useRunGateway()
  const client = useQueryClient()
  const mutationKey = ['instruction-delivery', sessionId] as const
  const delivery = useMutation({
    mutationKey,
    mutationFn: async ({ draft, runId }: InstructionAttempt) => {
      if (runId === null) await gateway.sendMessage(sessionId, draft.text, draft.submissionId)
      else await gateway.sendFollowUp(sessionId, runId, draft.text, draft.submissionId)
    },
    onSuccess: (_, { draft }) => {
      settleDraft(sessionId, draft.submissionId, 'delivered')
      return refreshRuns(gateway, client, sessionId)
    },
    onError: (error, { draft, runId }) => {
      if (!(error instanceof UnconfirmedDelivery)) {
        settleDraft(sessionId, draft.submissionId, 'rejected')
      }
      if (runId !== null) return refreshRuns(gateway, client, sessionId)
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
