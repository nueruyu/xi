import { expect, it } from 'vitest'
import { allowedHttpsHosts } from '@xi/shared/network-policy'
import { environmentDraftMigrator } from '@/infrastructure/environments/migrations'

it('migrates legacy repository policy and explicit HTTPS hosts without changing draft fields', () => {
  const draft = {
    name: 'Saved draft',
    image: 'python:3.11',
    repositories: 'example/tools',
  }
  const result = environmentDraftMigrator.migrate({
    version: 0,
    state: {
      drafts: {
        new: {
          ...draft,
          repositoryPolicy: '[repositories."example/tools"]\nread = "deny"',
          httpsHosts: 'mirror.example.org',
        },
      },
    },
  })
  const restored = result.state.drafts.new
  expect(result.migrated).toBe(true)
  expect(restored).toMatchObject(draft)
  expect(restored.environmentPolicy).toContain('read = "deny"')
  expect(allowedHttpsHosts(restored.environmentPolicy!)).toEqual(['mirror.example.org'])
})
