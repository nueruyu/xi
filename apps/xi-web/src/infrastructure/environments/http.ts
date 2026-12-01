import type { components, XiApiClient } from '@xi/api-client'
import type { EnvironmentGateway, EnvironmentInput } from '@/application/ports'
import type { Environment } from '@/domain/environment'

function toEnvironment(dto: components['schemas']['EnvironmentPayload']): Environment {
  return {
    environmentPolicy: dto.environment_policy ?? '',
    id: dto.id,
    name: dto.name,
    image: dto.image,
    repositories: dto.repositories,
    httpsHosts: dto.https_hosts,
  }
}

export class HttpEnvironmentGateway implements EnvironmentGateway {
  constructor(private readonly api: XiApiClient) {}

  async listEnvironments(): Promise<readonly Environment[]> {
    const result = await this.api.listEnvironments()
    return result.environments.map(toEnvironment)
  }

  async saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment> {
    const body = {
      name: input.name,
      image: input.image,
      repositories: input.repositories,
      environment_policy: input.environmentPolicy,
    }
    const result = id
      ? await this.api.updateEnvironment(id, body)
      : await this.api.createEnvironment(body)
    return toEnvironment(result.environment)
  }
}
