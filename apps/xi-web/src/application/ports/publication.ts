import type {
  ApprovalDecision,
  PublicationApprovals,
  PublicationDiff,
  PublicationScope,
} from '@/domain/publication'

export interface PublicationGateway {
  getPublicationApprovals(id: string): Promise<PublicationApprovals>
  getPublicationDiff(id: string, approvalId: string): Promise<PublicationDiff>
  decidePublication(id: string, approvalId: string, decision: ApprovalDecision): Promise<void>
  revokePublication(id: string, scope: PublicationScope): Promise<void>
}
