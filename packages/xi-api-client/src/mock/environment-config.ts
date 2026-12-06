import { repositorySlug } from '@xi/shared/repository-slug'
import { allowedHttpsHosts } from '@xi/shared/network-policy'
import type { ApiSchemas, EnvironmentConfigApi } from '../api.js'
import { HttpError } from '../http.js'
import { configPreview } from './config-preview.js'
import { policyDto } from './models.js'
import { parsePolicy } from './repository-policy.js'
import type { MockSessionStore } from './store.js'

export class MockEnvironmentConfigApi implements EnvironmentConfigApi {
  constructor(private readonly store: MockSessionStore) {}

  async getSessionConfig(id: string) {
    return policyDto(this.store.get(id).policy)
  }

  async saveSessionConfig(id: string, { session: text }: ApiSchemas['SaveSessionPolicyRequest']) {
    const detail = this.store.get(id)
    parsePolicy(text, detail.session.repositories)
    const policy = { ...detail.policy, session: text }
    allowedHttpsHosts(text, policy.inheritedHosts)
    this.store.put({ ...detail, policy })
    return policyDto(policy)
  }

  async previewEnvironmentConfig(body: ApiSchemas['PreviewEnvironmentConfigRequest']) {
    const repositories = body.repositories.map(repositorySlug)
    if (repositories.includes(null) || new Set(repositories).size !== repositories.length)
      throw new HttpError(422, 'Enter unique GitHub repositories.')
    return configPreview(
      body,
      repositories.filter((repo) => repo !== null),
    )
  }

  async previewSessionConfig(id: string, body: ApiSchemas['PreviewSessionConfigRequest']) {
    const { policy, session } = this.store.get(id)
    return configPreview(body, session.repositories, policy)
  }
}
