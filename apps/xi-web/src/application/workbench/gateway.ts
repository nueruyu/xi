import type {
  Activity,
  ApprovalDecision,
  MessageRef,
  PublicationApprovals,
  PublicationDiff,
  PublicationScope,
  Run,
} from '@/domain/run'
import type { Session, SessionListItem } from '@/domain/session'

// A compact snapshot includes full messages for the initial conversation page.
export const recentRunWindowSize = 50
// Maximum references accepted by each archive read.
export const messageBodyBatchSize = 32
export const characterSummaryBatchSize = 256

export type SessionConnection = 'connecting' | 'live' | 'disconnected'

export interface SessionDetail {
  session: Session
  runs: readonly Run[]
  events: readonly Activity[]
}

export interface SessionPolicy {
  environment: string
  session: string
}

export interface WorkbenchGateway {
  getRepositoryPolicy(id: string): Promise<SessionPolicy>
  saveRepositoryPolicy(id: string, text: string): Promise<SessionPolicy>
  listSessions(): Promise<readonly SessionListItem[]>
  getSession(id: string): Promise<SessionDetail>
  getActivityPage(id: string, after: number): Promise<readonly Activity[] | null>
  getToolPage(
    id: string,
    runId: string,
    after: number,
    through: number,
  ): Promise<readonly Activity[]>
  getMessageCharacters(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getMessageBodies(
    id: string,
    ids: readonly MessageRef[],
  ): Promise<ReadonlyMap<MessageRef, string | null>>
  getEvent(id: string, eventId: number): Promise<Activity>
  getPatch(id: string, eventId: number): Promise<string>
  getSessionRuns(id: string, after?: number): Promise<{ runs: readonly Run[]; partial: boolean }>
  createSession(environmentId: string, title: string): Promise<Session>
  renameSession(id: string, title: string): Promise<Session>
  deleteSession(id: string): Promise<void>
  sendMessage(id: string, prompt: string, submissionId?: string): Promise<Run>
  sendFollowUp(id: string, runId: string, prompt: string, submissionId?: string): Promise<void>
  stopRun(id: string, runId: string): Promise<void>
  cancelQueuedRun(id: string, runId: string): Promise<void>
  getPublicationApprovals(id: string): Promise<PublicationApprovals>
  getPublicationDiff(id: string, approvalId: string): Promise<PublicationDiff>
  decidePublication(id: string, approvalId: string, decision: ApprovalDecision): Promise<void>
  revokePublication(id: string, scope: PublicationScope): Promise<void>
  subscribe(
    id: string,
    after: number,
    onEvent: (event: Activity) => void,
    onConnection?: (status: SessionConnection) => void,
  ): () => void
}
