import type { RunStatus } from '@/domain/run'
export interface Session {
  readonly id: string
  readonly environmentId: string
  readonly environmentName: string
  readonly repositories: readonly string[]
  readonly title: string
  readonly storedTitle: string | null
  readonly summaryTitle: string | null
  readonly createdAt: string
  readonly deleting: boolean
}

export type SessionWorkState = 'approval' | 'running' | 'stopping' | 'queued'

export interface SessionListItem extends Session {
  readonly workState: SessionWorkState | null
  readonly queuedRuns: number
  readonly lastEventId?: number
}

export const sessionTitleLimit = 200

export function hasGeneratedSessionTitle(session: Session): boolean {
  return session.storedTitle === null && session.summaryTitle !== null
}

export function sessionWorkState(
  queue: { current?: { status: RunStatus }; queuedCount: number },
  awaitingApproval: boolean,
  stopRequested = false,
): SessionWorkState | null {
  if (!queue.current && !queue.queuedCount) return null
  if (stopRequested || queue.current?.status === 'stopping') return 'stopping'
  if (!queue.current) return 'queued'
  return awaitingApproval ? 'approval' : 'running'
}

export { matchingSessions } from './session-search'
