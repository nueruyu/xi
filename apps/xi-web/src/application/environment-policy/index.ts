import { repositorySlug } from '@/domain/environment'
import template from './repository-policy.toml?raw'

const networkTemplate = `[network.allowed_https_hosts]
# inherit = true
# add = ["docs.example.org"]
# remove = []

`

export function environmentPolicyTemplate(repositories: readonly string[]) {
  const slugs = new Set(repositories.map(repositorySlug).filter((slug) => slug !== null))
  return {
    canInsert: slugs.size > 0,
    text:
      networkTemplate +
      (slugs.size
        ? [...slugs]
            .map((slug) => template.replace('"owner/repository"', JSON.stringify(slug)))
            .join('\n')
        : template),
  }
}
