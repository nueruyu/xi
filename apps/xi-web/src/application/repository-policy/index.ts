import { repositorySlug } from '@/domain/environment'
import template from './repository-policy.toml?raw'

export function repositoryPolicyTemplate(repositories: readonly string[]) {
  const slugs = new Set(repositories.map(repositorySlug).filter((slug) => slug !== null))
  return {
    canInsert: slugs.size > 0,
    text: slugs.size
      ? [...slugs]
          .map((slug) => template.replace('"owner/repository"', JSON.stringify(slug)))
          .join('\n')
      : template,
  }
}
