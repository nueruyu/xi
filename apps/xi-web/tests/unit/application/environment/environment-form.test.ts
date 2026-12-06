import { expect, it } from 'vitest'
import {
  environmentDraft,
  environmentInput,
  sameEnvironmentFields,
  validateEnvironment,
} from '@/application/environment/environment-form'

it('parses one repository per line and leaves the policy empty by default', () => {
  const draft = environmentDraft()
  draft.repositories = ' Owner/Repo \r\n\n  other/repo  '
  expect(environmentInput(draft)).toMatchObject({
    image: 'nikolaik/python-nodejs:python3.11-nodejs24-bookworm',
    repositories: ['Owner/Repo', 'other/repo'],
    environmentPolicy: '',
  })
})

it('preserves the saved policy for legacy drafts and allows it to be cleared explicitly', () => {
  const selected = {
    id: 'e',
    name: 'Env',
    image: 'node',
    repositories: [],
    httpsHosts: [],
    environmentPolicy: '# saved',
  }
  const draft = environmentDraft(selected)
  delete draft.environmentPolicy
  expect(environmentInput(draft, selected).environmentPolicy).toBe('# saved')
  expect(environmentInput({ ...draft, environmentPolicy: '' }, selected).environmentPolicy).toBe('')
})

it('validates fields independently and compares saved inputs semantically', () => {
  const input = environmentInput(environmentDraft())
  expect(validateEnvironment(input)).toEqual({
    name: 'Enter an environment name.',
    repositories: 'Enter at least one repository.',
  })
  const valid = { ...input, name: 'Environment', repositories: ['owner/repo'] }
  expect(validateEnvironment(valid)).toEqual({})
  expect(validateEnvironment({ ...valid, repositories: ['invalid'] })).toHaveProperty(
    'repositories',
  )
  expect(
    validateEnvironment({
      ...valid,
      repositories: ['owner/repo', 'https://github.com/Owner/Repo.git'],
    }),
  ).toHaveProperty('repositories')
  expect(
    sameEnvironmentFields(valid, { ...valid, repositories: ['https://github.com/Owner/Repo.git'] }),
  ).toBe(true)
  expect(sameEnvironmentFields(valid, { ...valid, environmentPolicy: '# changed' })).toBe(true)
})
