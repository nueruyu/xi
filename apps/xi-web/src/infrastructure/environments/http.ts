import type { EnvironmentGateway, EnvironmentInput } from '@/application/environments'
import type { Environment } from '@/domain/environment'
import { request } from '@/infrastructure/http'

interface EnvironmentDTO {
  id: string
  name: string
  image: string
  repositories: string[]
}

function toEnvironment(dto: EnvironmentDTO): Environment {
  return { id: dto.id, name: dto.name, image: dto.image, repositories: dto.repositories }
}

export class HttpEnvironmentGateway implements EnvironmentGateway {
  async listEnvironments(): Promise<readonly Environment[]> {
    const result = await request<{ environments: EnvironmentDTO[] }>('/environments')
    return result.environments.map(toEnvironment)
  }

  async saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment> {
    const result = await request<{ environment: EnvironmentDTO }>(
      id ? `/environments/${encodeURIComponent(id)}` : '/environments',
      id ? 'PUT' : 'POST', input,
    )
    return toEnvironment(result.environment)
  }
}
