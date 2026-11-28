import type { EnvironmentGateway, EnvironmentInput } from '@/application/environment'
import { repositorySlug, type Environment } from '@/domain/environment'

import { parsePolicy } from './mock-policy'

const storageKey = 'xi.mock.environments'
const sample: Environment = {
  httpsHosts: [],
  id: 'preview',
  name: 'Example workspace',
  image: 'python:3.11',
  repositories: ['example/xi', 'example/tools'],
}

export class MockEnvironmentGateway implements EnvironmentGateway {
  async listEnvironments(): Promise<readonly Environment[]> {
    const saved = localStorage.getItem(storageKey)
    return saved
      ? (JSON.parse(saved) as Environment[]).map((item) => ({
          ...item,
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
    const httpsHosts = [...new Set(input.httpsHosts.map((host) => host.trim().toLowerCase()))]
    const label = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/
    if (
      httpsHosts.length > 64 ||
      httpsHosts.some((host) => {
        const parts = host.split('.')
        return (
          host.length > 253 ||
          parts.length < 2 ||
          /^\d+$/.test(parts.at(-1)!) ||
          parts.some((value) => !label.test(value))
        )
      })
    )
      throw new Error('Enter exact HTTPS hostnames such as pypi.org, without URLs or wildcards.')
    const existing = await this.listEnvironments()
    const repositoryPolicy =
      input.repositoryPolicy ?? existing.find((env) => env.id === id)?.repositoryPolicy ?? ''
    parsePolicy(repositoryPolicy, repositories)
    const env = {
      ...input,
      repositoryPolicy,
      httpsHosts,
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
