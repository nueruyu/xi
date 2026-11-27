import type { Activity, Publication, Run, Session } from '@/domain/session'

export interface SessionDetail {
  session: Session
  runs: readonly Run[]
  events: readonly Activity[]
}

export interface SessionGateway {
  listSessions(): Promise<readonly Session[]>
  getSession(id: string): Promise<SessionDetail>
  createSession(environmentId: string, title: string): Promise<Session>
  deleteSession(id: string): Promise<void>
  sendMessage(id: string, prompt: string, publication?: Publication): Promise<Run>
  subscribe(id: string, after: number, onEvent: (event: Activity) => void): () => void
}
