import type { SessionPolicy, SessionGateway } from '@/application/ports'
import type { Session, SessionListItem } from '@/domain/session'
import { toSession, type SessionDTO, type SessionListItemDTO } from './models'
import { request } from '@/infrastructure/http'
import { sessionPath } from './path'

interface SessionPolicyDTO {
  environment: string
  session: string
  inherited_https_hosts: string[]
}

function toPolicy(dto: SessionPolicyDTO): SessionPolicy {
  return {
    environment: dto.environment,
    session: dto.session,
    inheritedHosts: dto.inherited_https_hosts,
  }
}

export class HttpSessionGateway implements SessionGateway {
  async getSessionPolicy(id: string) {
    return toPolicy(await request<SessionPolicyDTO>(sessionPath(id) + '/environment-policy'))
  }

  async saveSessionPolicy(id: string, text: string) {
    return toPolicy(
      await request<SessionPolicyDTO>(sessionPath(id) + '/environment-policy', 'PUT', {
        session: text,
      }),
    )
  }

  async listSessions(): Promise<readonly SessionListItem[]> {
    const data = await request<{ sessions: SessionListItemDTO[] }>('/sessions')
    return data.sessions.map((item) => ({
      ...toSession(item),
      workState: item.work_state ?? null,
      queuedRuns: item.queued_runs ?? 0,
      lastEventId: item.last_event_id,
    }))
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const data = await request<{ session: SessionDTO }>('/sessions', 'POST', {
      environment_id: environmentId,
      title,
    })
    return toSession(data.session)
  }

  async renameSession(id: string, title: string): Promise<Session> {
    return toSession(await request<SessionDTO>(sessionPath(id), 'PATCH', { title }))
  }

  async deleteSession(id: string): Promise<void> {
    await request<void>(sessionPath(id), 'DELETE')
  }
}
