export interface Session {
  readonly id: string
  readonly environmentId: string
  readonly environmentName: string
  readonly repositories: readonly string[]
  readonly title: string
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
