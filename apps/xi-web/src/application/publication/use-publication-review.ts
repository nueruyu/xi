import { usePublicationDiff } from '@/application/queries'
import type { PublicationProposal } from '@/domain/publication'

export function usePublicationReview(
  sessionId: string,
  proposal: PublicationProposal,
  open: boolean,
) {
  const query = usePublicationDiff(sessionId, proposal.id, open && Boolean(proposal.commit))
  return {
    diff: query.data,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
