export interface Environment {
  readonly environmentPolicy?: string
  readonly id: string
  readonly name: string
  readonly httpsHosts: readonly string[]
  readonly image: string
  readonly repositories: readonly string[]
}

export { repositorySlug } from '@xi/shared/repository-slug'
export {
  normalizeHttpsHosts,
  defaultHttpsHosts,
  defaultEnvironmentImage,
  allowedHttpsHosts,
  webResearchPolicy,
} from '@xi/shared/network-policy'

export const environmentNameLimit = 100
