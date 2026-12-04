import { useInstructionDeliveryQuery } from '@/application/queries'
import { settleDraft } from './draft'

export function useInstructionDelivery(sessionId: string, submissionId?: string) {
  return useInstructionDeliveryQuery(sessionId, submissionId, (id, outcome) =>
    settleDraft(sessionId, id, outcome),
  )
}
