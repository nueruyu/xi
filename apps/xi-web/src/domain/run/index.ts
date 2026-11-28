export type RunStatus =
  | 'queued'
  | 'running'
  | 'stopping'
  | 'stopped'
  | 'cancelled'
  | 'completed'
  | 'failed'
  | 'interrupted'

export type MessageRef = number | string

export interface InstructionText {
  readonly prompt: string
  readonly promptRef?: string
  readonly searchCharacters?: string | null
}

export interface FollowUp extends InstructionText {
  readonly id: string
  readonly delivered: boolean
}

export interface Run extends InstructionText {
  readonly id: string
  readonly status: RunStatus
  readonly createdAt: string
  readonly followUps: readonly FollowUp[]
}

function isInProgress(run: Run) {
  return run.status === 'running' || run.status === 'stopping'
}

export const Run = {
  isInProgress,
  isActive: (run: Run) => run.status === 'queued' || isInProgress(run),
}

export function runQueue(runs: readonly Run[]) {
  const current = runs.find(isInProgress)
  const queuedCount = runs.filter((run) => run.status === 'queued').length
  return { current, queuedCount, active: Boolean(current) || queuedCount > 0 }
}

export const instructionLimit = 100_000

export interface Activity {
  readonly id: number
  readonly runId: string
  readonly kind: string
  readonly text: string
  readonly searchCharacters?: string | null
  readonly textDeferred?: boolean
  readonly detailDeferred?: boolean
  readonly toolCallId?: string | null
  readonly observedAt?: string | null
  readonly detail: string | null
  readonly repository: string | null
}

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
