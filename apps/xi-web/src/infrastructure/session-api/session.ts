import type { components, XiApiClient } from '@xi/api-client'
import type { SessionPolicy, SessionGateway } from '@/application/ports'
import type { Session, SessionListItem } from '@/domain/session'
import { toSession } from './models'

function toPolicy(dto: components['schemas']['SessionPolicyDTO']): SessionPolicy {
  return {
    environment: dto.environment,
    session: dto.session,
    inheritedHosts: dto.inherited_https_hosts,
  }
}

export class HttpSessionGateway implements SessionGateway {
  constructor(private readonly api: XiApiClient) {}

  async getSessionPolicy(id: string) {
    return toPolicy(await this.api.getSessionPolicy(id))
  }

  async saveSessionPolicy(id: string, text: string) {
    return toPolicy(await this.api.saveSessionPolicy(id, { session: text }))
  }

  async listSessions(): Promise<readonly SessionListItem[]> {
    const data = await this.api.listSessions()
    return data.sessions.map((item) => ({
      ...toSession(item),
      workState: item.work_state ?? null,
      queuedRuns: item.queued_runs ?? 0,
      lastEventId: item.last_event_id,
    }))
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const data = await this.api.createSession({ environment_id: environmentId, title })
    return toSession(data.session)
  }

  async renameSession(id: string, title: string): Promise<Session> {
    return toSession(await this.api.renameSession(id, { title }))
  }

  deleteSession(id: string): Promise<void> {
    return this.api.deleteSession(id)
  }
}
