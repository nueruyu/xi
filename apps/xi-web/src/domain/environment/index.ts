export interface Environment {
  readonly repositoryPolicy?: string
  readonly id: string
  readonly name: string
  readonly httpsHosts: readonly string[]
  readonly image: string
  readonly repositories: readonly string[]
}

export { repositorySlug } from './repository-slug'
export { normalizeHttpsHosts } from './https-hosts'

export const environmentNameLimit = 100
export const defaultEnvironmentImage = 'python:3.11'
