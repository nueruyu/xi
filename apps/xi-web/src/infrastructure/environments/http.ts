import type { EnvironmentGateway, EnvironmentInput } from '@/application/environment'
import type { Environment } from '@/domain/environment'
import { request } from '@/infrastructure/http'

interface EnvironmentDTO {
  id: string
  name: string
  image: string
  https_hosts: string[]
  repositories: string[]
}

function toEnvironment(dto: EnvironmentDTO): Environment {
  return { id: dto.id, name: dto.name, image: dto.image, repositories: dto.repositories, httpsHosts: dto.https_hosts }
}

export class HttpEnvironmentGateway implements EnvironmentGateway {
  async listEnvironments(): Promise<readonly Environment[]> {
    const result = await request<{ environments: EnvironmentDTO[] }>('/environments')
    return result.environments.map(toEnvironment)
  }

  async saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment> {
    const result = await request<{ environment: EnvironmentDTO }>(
      id ? `/environments/${encodeURIComponent(id)}` : '/environments',
      id ? 'PUT' : 'POST', { name: input.name, image: input.image, repositories: input.repositories, https_hosts: input.httpsHosts },
    )
    return toEnvironment(result.environment)
  }
}
