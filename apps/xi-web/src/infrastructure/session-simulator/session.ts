import type { SessionGateway, EnvironmentGateway } from '@/application/ports'
import type { MockSessionStore } from './store'
import type { MockRepositoryAccess } from './repository-access'
import {
  sessionTitleLimit,
  sessionWorkState,
  type Session,
  type SessionListItem,
} from '@/domain/session'
import { allowedHttpsHosts } from '@/domain/environment'
import { runQueue, Run } from '@/domain/run'
import { parsePolicy } from '@/infrastructure/environments'
import { exceedsCodePoints } from '@/lib/text-length'

export class MockSessionGateway implements SessionGateway {
  constructor(
    private store: MockSessionStore,
    private environments: EnvironmentGateway,
    private access: MockRepositoryAccess,
    private forgetSubmissions: (id: string) => void,
  ) {}

  async getSessionPolicy(id: string) {
    const detail = this.store.get(id)
    const policy = detail.policy ?? { environment: '', session: '' }
    return {
      ...policy,
      inheritedHosts: policy.inheritedHosts ?? allowedHttpsHosts(policy.environment, []),
    }
  }

  async saveSessionPolicy(id: string, text: string) {
    const detail = this.store.get(id)
    parsePolicy(text, detail.session.repositories)
    const policy = {
      ...detail.policy,
      environment: detail.policy?.environment ?? '',
      session: text,
    }
    allowedHttpsHosts(text, policy.inheritedHosts ?? allowedHttpsHosts(policy.environment, []))
    this.store.put({ ...detail, policy })
    return policy
  }

  async listSessions(): Promise<readonly SessionListItem[]> {
    return [...this.store.all()]
      .map((detail): SessionListItem => {
        const queue = runQueue(detail.runs)
        return {
          ...detail.session,
          queuedRuns: queue.queuedCount,
          lastEventId: detail.events.at(-1)?.id ?? 0,
          workState: sessionWorkState(queue, Boolean(this.access.pending(detail.session.id))),
        }
      })
      .reverse()
  }

  async createSession(environmentId: string, title: string): Promise<Session> {
    const env = (await this.environments.listEnvironments()).find(
      (item) => item.id === environmentId,
    )
    if (!env) throw new Error('Environment not found.')
    const session = {
      id: crypto.randomUUID(),
      environmentId,
      environmentName: env.name,
      repositories: env.repositories,
      title: title.trim() || 'New session',
      createdAt: new Date().toISOString(),
      deleting: false,
    }
    this.store.put({
      session,
      policy: {
        environment: env.environmentPolicy ?? '',
        session: '',
        inheritedHosts: env.httpsHosts,
      },
      runs: [],
      events: [],
    })
    return session
  }

  async renameSession(id: string, title: string): Promise<Session> {
    const detail = this.store.get(id)
    if (detail.session.deleting) throw new Error('The session is deleting.')
    title = title.trim()
    if (!title || exceedsCodePoints(title, sessionTitleLimit))
      throw new Error(`Enter a session title of 1 to ${sessionTitleLimit} characters.`)
    const session = { ...detail.session, title }
    this.store.put({ ...detail, session })
    return session
  }

  async deleteSession(id: string) {
    if (this.store.get(id).runs.some(Run.isActive))
      throw new Error('Wait for the active run to finish before deleting.')
    this.store.remove(id)
    this.access.clear(id)
    this.forgetSubmissions(id)
  }
}
