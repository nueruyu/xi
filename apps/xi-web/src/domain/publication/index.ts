export interface PublicationScope {
  readonly action:
    | 'read'
    | 'push'
    | 'pull_request'
    | 'pull_request_update'
    | 'pull_request_merge'
    | 'issue_write'
    | 'comment_write'
    | 'manage_branch'
    | 'manage_pull_request'
  readonly repository: string
  readonly branch: string
  readonly number?: number | null
  readonly comment_id?: string | null
}

export interface PublicationProposal extends PublicationScope {
  readonly canGrant?: boolean
  readonly id: string
  readonly runId: string
  readonly commit: string
  readonly title: string | null
  readonly body: string | null
  readonly baseBranch: string | null
  readonly operation?: string | null
  readonly changes?: string | null
}

export interface ManagedTarget {
  readonly repository: string
  readonly branch?: string | null
  readonly number?: number | null
}

export interface PublicationApprovals {
  readonly pending: readonly PublicationProposal[]
  readonly grants: readonly PublicationScope[]
  readonly managedTargets: readonly ManagedTarget[]
}

export interface PublicationDiff {
  readonly baseCommit: string
  readonly commit: string
  readonly patch: string
}

export type ApprovalDecision = 'once' | 'session' | 'deny'
