import type { Environment } from '@/domain/environment'

export interface EnvironmentInput {
  environmentPolicy?: string
  name: string
  image: string
  repositories: string[]
}

export interface EnvironmentGateway {
  listEnvironments(): Promise<readonly Environment[]>
  saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment>
}
