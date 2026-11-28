export interface PublicationScope {
  readonly action: 'read' | 'push' | 'pull_request'
  readonly repository: string
  readonly branch: string
}

export interface PublicationProposal extends PublicationScope {
  readonly canGrant?: boolean
  readonly id: string
  readonly runId: string
  readonly commit: string
  readonly title: string | null
  readonly body: string | null
  readonly baseBranch: string | null
}

export interface PublicationApprovals {
  readonly pending: readonly PublicationProposal[]
  readonly grants: readonly PublicationScope[]
}

export interface PublicationDiff {
  readonly baseCommit: string
  readonly commit: string
  readonly patch: string
}

export type ApprovalDecision = 'once' | 'session' | 'deny'
