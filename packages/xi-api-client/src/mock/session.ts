import { allowedHttpsHosts } from '@xi/shared/network-policy'
import type { ApiSchemas, EnvironmentApi, SessionApi } from '../api.js'
import { HttpError } from '../http.js'
import { runInProgress, runIsActive, policyDto, sessionDto } from './models.js'
import type { MockSessionStore } from './store.js'
import type { MockRepositoryAccess } from './repository-access.js'
import { parsePolicy } from './repository-policy.js'

const sessionTitleLimit = 200

export class MockSessionApi implements SessionApi {
  constructor(
    private store: MockSessionStore,
    private environments: EnvironmentApi,
    private access: MockRepositoryAccess,
    private forgetSubmissions: (id: string) => void,
  ) {}

  async getSessionPolicy(id: string) {
    return policyDto(this.store.get(id).policy)
  }

  async saveSessionPolicy(id: string, { session: text }: ApiSchemas['SaveSessionPolicyRequest']) {
    const detail = this.store.get(id)
    parsePolicy(text, detail.session.repositories)
    const policy = { ...detail.policy, session: text }
    allowedHttpsHosts(text, policy.inheritedHosts)
    this.store.put({ ...detail, policy })
    return policyDto(policy)
  }

  async listSessions() {
    const sessions = [...this.store.all()]
      .map((detail): ApiSchemas['SessionListItemDTO'] => {
        const current = detail.runs.find(runInProgress)
        const queued = detail.runs.filter((run) => run.status === 'queued').length
        const workState =
          current?.status === 'stopping'
            ? 'stopping'
            : current
              ? this.access.pending(detail.session.id)
                ? 'approval'
                : 'running'
              : queued
                ? 'queued'
                : null
        return {
          ...sessionDto(detail.session),
          queued_runs: queued,
          last_event_id: detail.events.at(-1)?.id ?? 0,
          work_state: workState,
        }
      })
      .reverse()
    return { sessions }
  }

  async createSession({
    environment_id: environmentId,
    title = '',
  }: ApiSchemas['CreateSessionRequest']) {
    const env = (await this.environments.listEnvironments()).environments.find(
      (item) => item.id === environmentId,
    )
    if (!env) throw new HttpError(404, 'Environment not found.')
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
        environment: env.environment_policy ?? '',
        session: '',
        inheritedHosts: env.https_hosts,
      },
      runs: [],
      events: [],
    })
    return { session: sessionDto(session) }
  }

  async renameSession(id: string, body: ApiSchemas['RenameSessionRequest']) {
    const detail = this.store.get(id)
    if (detail.session.deleting) throw new HttpError(409, 'The session is deleting.')
    const title = body.title.trim()
    if (!title || [...title].length > sessionTitleLimit)
      throw new HttpError(422, `Enter a session title of 1 to ${sessionTitleLimit} characters.`)
    const session = { ...detail.session, title }
    this.store.put({ ...detail, session })
    return sessionDto(session)
  }

  async deleteSession(id: string) {
    if (this.store.get(id).runs.some(runIsActive))
      throw new HttpError(409, 'Wait for the active run to finish before deleting.')
    this.store.remove(id)
    this.access.clear(id)
    this.forgetSubmissions(id)
  }
}
