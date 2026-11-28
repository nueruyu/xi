import type { Session, SessionListItem } from '@/domain/session'

export interface SessionPolicy {
  environment: string
  session: string
}

export interface SessionGateway {
  getRepositoryPolicy(id: string): Promise<SessionPolicy>
  saveRepositoryPolicy(id: string, text: string): Promise<SessionPolicy>
  listSessions(): Promise<readonly SessionListItem[]>
  createSession(environmentId: string, title: string): Promise<Session>
  renameSession(id: string, title: string): Promise<Session>
  deleteSession(id: string): Promise<void>
}
