import {
  defaultEnvironmentImage,
  environmentNameLimit,
  repositorySlug,
  type Environment,
} from '@/domain/environment'

export interface EnvironmentInput {
  environmentPolicy: string
  name: string
  image: string
  repositories: string[]
}

export interface EnvironmentDraft {
  name: string
  environmentPolicy?: string
  image: string
  repositories: string
}

export function environmentDraft(selected?: Environment): EnvironmentDraft {
  return {
    environmentPolicy: selected?.environmentPolicy ?? '',
    name: selected?.name ?? '',
    image: selected?.image ?? defaultEnvironmentImage,
    repositories: selected?.repositories.join('\n') ?? '',
  }
}

export function environmentInput(
  draft: EnvironmentDraft,
  selected?: Environment,
): EnvironmentInput {
  return {
    name: draft.name,
    image: draft.image,
    repositories: draft.repositories
      .split(/\r?\n/)
      .map((repo) => repo.trim())
      .filter(Boolean),
    environmentPolicy: draft.environmentPolicy ?? selected?.environmentPolicy ?? '',
  }
}

export type EnvironmentField = 'name' | 'image' | 'repositories'
export type EnvironmentErrors = Partial<Record<EnvironmentField, string>>

export function validateEnvironment(input: EnvironmentInput): EnvironmentErrors {
  const errors: EnvironmentErrors = {}
  if (!input.name.trim()) errors.name = 'Enter an environment name.'
  else if ([...input.name].length > environmentNameLimit)
    errors.name = `Use up to ${environmentNameLimit} characters.`
  if (!input.image.trim()) errors.image = 'Enter a VM image.'
  const repositories = input.repositories.map(repositorySlug)
  if (!repositories.length) errors.repositories = 'Enter at least one repository.'
  else if (repositories.some((repo) => repo === null))
    errors.repositories = 'Use owner/repository or a GitHub HTTPS URL.'
  else if (new Set(repositories).size !== repositories.length)
    errors.repositories = 'Each repository must be unique.'
  return errors
}

export function sameEnvironmentInput(a: EnvironmentInput, b: EnvironmentInput): boolean {
  return (
    a.name.trim() === b.name.trim() &&
    a.image.trim() === b.image.trim() &&
    a.environmentPolicy === b.environmentPolicy &&
    a.repositories.length === b.repositories.length &&
    a.repositories.every((repo, index) => {
      const other = b.repositories[index]
      return (
        repo === other ||
        (repositorySlug(repo) !== null && repositorySlug(repo) === repositorySlug(other))
      )
    })
  )
}
