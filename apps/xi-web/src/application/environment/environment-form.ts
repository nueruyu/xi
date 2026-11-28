import { defaultEnvironmentImage, type Environment } from '@/domain/environment'

export interface EnvironmentDraft {
  name: string
  repositoryPolicy?: string
  httpsHosts: string
  image: string
  repositories: string
}

export function environmentDraft(selected?: Environment): EnvironmentDraft {
  return {
    repositoryPolicy: selected?.repositoryPolicy ?? '',
    name: selected?.name ?? '',
    image: selected?.image ?? defaultEnvironmentImage,
    repositories: selected?.repositories.join('\n') ?? '',
    httpsHosts: selected?.httpsHosts.join('\n') ?? '',
  }
}

function parseHostList(value?: string | null) {
  return (value ?? '').split(/\s+/).filter(Boolean)
}

export function withPyPIHosts(value: string) {
  return [...new Set([...parseHostList(value), 'pypi.org', 'files.pythonhosted.org'])].join('\n')
}

export function environmentInput(draft: EnvironmentDraft, selected?: Environment) {
  return {
    name: draft.name,
    image: draft.image,
    repositories: draft.repositories
      .split(/\r?\n/)
      .map((repo) => repo.trim())
      .filter(Boolean),
    httpsHosts: parseHostList(draft.httpsHosts),
    repositoryPolicy: draft.repositoryPolicy ?? selected?.repositoryPolicy ?? '',
  }
}
