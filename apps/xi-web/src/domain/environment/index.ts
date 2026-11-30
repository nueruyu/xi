export interface Environment {
  readonly environmentPolicy?: string
  readonly id: string
  readonly name: string
  readonly httpsHosts: readonly string[]
  readonly image: string
  readonly repositories: readonly string[]
}

export { repositorySlug } from './repository-slug'
export {
  normalizeHttpsHosts,
  defaultHttpsHosts,
  allowedHttpsHosts,
  legacyPolicy,
} from './https-hosts'

export const environmentNameLimit = 100
export const defaultEnvironmentImage = 'nikolaik/python-nodejs:python3.11-nodejs24-bookworm'
