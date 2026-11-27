import type { EnvironmentGateway, EnvironmentInput } from '@/application/environments'
import type { Environment } from '@/domain/environment'

const storageKey = 'xi.mock.environments'
const sample: Environment = {
  id: 'preview', name: 'Example workspace', image: 'python:3.11', repositories: ['example/xi', 'example/tools'],
}

export class MockEnvironmentGateway implements EnvironmentGateway {
  async listEnvironments(): Promise<readonly Environment[]> {
    const saved = localStorage.getItem(storageKey)
    return saved ? JSON.parse(saved) as Environment[] : [sample]
  }

  async saveEnvironment(input: EnvironmentInput, id?: string): Promise<Environment> {
    const repositories = input.repositories.map((repo) =>
      repo.trim().replace(/^https:\/\/github\.com\//i, '').replace(/\.git$/, '').toLowerCase(),
    )
    if (!input.name.trim() || !input.image.trim() || repositories.length === 0 ||
        repositories.some((repo) => !/^[-a-zA-Z0-9_.]+\/[-a-zA-Z0-9_.]+$/.test(repo)) ||
        new Set(repositories).size !== repositories.length) {
      throw new Error('Enter a name, image and unique GitHub repositories.')
    }
    const env = { ...input, id: id ?? crypto.randomUUID(), repositories }
    const existing = await this.listEnvironments()
    localStorage.setItem(storageKey, JSON.stringify([...existing.filter((item) => item.id !== env.id), env]))
    return env
  }
}
