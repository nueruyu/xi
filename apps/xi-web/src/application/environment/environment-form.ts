import { defaultEnvironmentImage, type Environment } from '@/domain/environment'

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
