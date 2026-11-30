import type { EnvironmentGateway, EnvironmentInput } from '@/application/ports'
import {
  defaultEnvironmentImage,
  allowedHttpsHosts,
  defaultHttpsHosts,
  repositorySlug,
  type Environment,
} from '@/domain/environment'

import { legacyPolicy } from './legacy-policy'
import { parsePolicy } from './mock-policy'

const storageKey = 'xi.mock.environments'
const sample: Environment = {
  environmentPolicy: '',
  httpsHosts: defaultHttpsHosts,
  id: 'preview',
  name: 'Example workspace',
  image: defaultEnvironmentImage,
  repositories: ['example/xi', 'example/tools'],
}

export class MockEnvironmentGateway implements EnvironmentGateway {
  async listEnvironments(): Promise<readonly Environment[]> {
    const saved = localStorage.getItem(storageKey)
    return saved
      ? (JSON.parse(saved) as (Environment & { repositoryPolicy?: string })[]).map((item) => ({
          ...item,
          environmentPolicy:
            item.environmentPolicy ??
            legacyPolicy(item.repositoryPolicy ?? '', item.httpsHosts ?? []),
          httpsHosts: item.httpsHosts ?? [],
        }))
      : [sample]
  }

  async saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment> {
    const parsed = input.repositories.map(repositorySlug)
    if (
      !input.name.trim() ||
      !input.image.trim() ||
      parsed.length === 0 ||
      parsed.includes(null) ||
      new Set(parsed).size !== parsed.length
    ) {
      throw new Error('Enter a name, image and unique GitHub repositories.')
    }
    const repositories = parsed.filter((repo) => repo !== null)
    const existing = await this.listEnvironments()
    const environmentPolicy =
      input.environmentPolicy ?? existing.find((env) => env.id === id)?.environmentPolicy ?? ''
    parsePolicy(environmentPolicy, repositories)
    const env = {
      ...input,
      environmentPolicy,
      httpsHosts: allowedHttpsHosts(environmentPolicy),
      id: id ?? crypto.randomUUID(),
      repositories,
    }
    localStorage.setItem(
      storageKey,
      JSON.stringify([...existing.filter((item) => item.id !== env.id), env]),
    )
    return env
  }
}
