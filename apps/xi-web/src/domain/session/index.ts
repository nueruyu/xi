export interface Session {
  readonly id: string
  readonly environmentId: string
  readonly environmentName: string
  readonly repositories: readonly string[]
  readonly title: string
  readonly createdAt: string
  readonly deleting: boolean
}

export type Publication = 'none' | 'push' | 'pull_request'
export type RunStatus = 'queued' | 'running' | 'stopping' | 'stopped' | 'completed' | 'failed' | 'interrupted'

export interface Run {
  readonly id: string
  readonly prompt: string
  readonly publication: Publication
  readonly status: RunStatus
  readonly createdAt: string
}

export const Run = {
  isActive: (run: Run) => run.status === 'queued' || run.status === 'running' || run.status === 'stopping',
}

export interface Activity {
  readonly id: number
  readonly runId: string
  readonly kind: string
  readonly text: string
  readonly detail: string | null
  readonly repository: string | null
}
