import { parse, stringify } from 'smol-toml'
import {
  defaultEnvironmentImage,
  allowedHttpsHosts,
  defaultHttpsHosts,
  legacyPolicy,
} from '@xi/shared/network-policy'
import { repositorySlug } from '@xi/shared/repository-slug'
import type { ApiSchemas, EnvironmentApi } from '../api.js'
import { HttpError } from '../http.js'
import type { MockStorage } from './models.js'
import { parsePolicy } from './repository-policy.js'

type StoredEnvironment = Omit<
  ApiSchemas['EnvironmentPayload'],
  'environment_policy' | 'https_hosts' | 'repository_policy'
> & {
  environmentPolicy?: string
  httpsHosts?: readonly string[]
  repositoryPolicy?: string
}

const storageKey = 'xi.mock.environments'
const sample: StoredEnvironment = {
  environmentPolicy: '',
  httpsHosts: defaultHttpsHosts,
  id: 'preview',
  name: 'Example workspace',
  image: defaultEnvironmentImage,
  repositories: ['example/xi', 'example/tools'],
}

function environmentDto({
  environmentPolicy,
  httpsHosts,
  repositoryPolicy,
  ...environment
}: StoredEnvironment): ApiSchemas['EnvironmentPayload'] {
  const text = environmentPolicy ?? legacyPolicy(repositoryPolicy ?? '', httpsHosts ?? [])
  const { repositories, ...otherSections } = parse(text)
  return {
    ...environment,
    environment_policy: text,
    https_hosts: [...(httpsHosts ?? [])],
    repository_policy: Object.keys(otherSections).length
      ? repositories
        ? stringify({ repositories })
        : ''
      : text,
  }
}

export class MockEnvironmentApi implements EnvironmentApi {
  constructor(private readonly storage: MockStorage) {}

  private stored(): StoredEnvironment[] {
    const saved = this.storage.getItem(storageKey)
    return saved ? (JSON.parse(saved) as StoredEnvironment[]) : [sample]
  }

  async listEnvironments() {
    return { environments: this.stored().map(environmentDto) }
  }

  async createEnvironment(input: ApiSchemas['EnvironmentWrite']) {
    return this.saveEnvironment(crypto.randomUUID(), input)
  }

  async updateEnvironment(id: string, input: ApiSchemas['EnvironmentWrite']) {
    return this.saveEnvironment(id, input)
  }

  private saveEnvironment(id: string, input: ApiSchemas['EnvironmentWrite']) {
    const parsed = input.repositories.map(repositorySlug)
    const image = input.image ?? defaultEnvironmentImage
    if (
      !input.name.trim() ||
      !image.trim() ||
      !parsed.length ||
      parsed.includes(null) ||
      new Set(parsed).size !== parsed.length
    )
      throw new HttpError(422, 'Enter a name, image and unique GitHub repositories.')
    const repositories = parsed.filter((repo) => repo !== null)
    const existing = this.stored()
    const previous = existing.find((environment) => environment.id === id)
    let environmentPolicy =
      input.environment_policy ??
      input.repository_policy ??
      (previous && environmentDto(previous).environment_policy) ??
      ''
    if (input.https_hosts != null)
      environmentPolicy = legacyPolicy(environmentPolicy, input.https_hosts)
    parsePolicy(environmentPolicy, repositories)
    const environment = {
      id,
      name: input.name,
      image,
      repositories,
      environmentPolicy,
      httpsHosts: allowedHttpsHosts(environmentPolicy),
    }
    this.storage.setItem(
      storageKey,
      JSON.stringify([...existing.filter((item) => item.id !== id), environment]),
    )
    return { environment: environmentDto(environment) }
  }
}
