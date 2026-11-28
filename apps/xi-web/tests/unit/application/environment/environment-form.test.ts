import { expect, it } from 'vitest'
import {
  environmentDraft,
  environmentInput,
  withPyPIHosts,
} from '@/application/environment/environment-form'

it('parses one repository per line and whitespace-separated hosts', () => {
  const draft = environmentDraft()
  draft.repositories = ' Owner/Repo \r\n\n  other/repo  '
  draft.httpsHosts = withPyPIHosts('example.org\t pypi.org')
  expect(environmentInput(draft)).toMatchObject({
    image: 'python:3.11',
    repositories: ['Owner/Repo', 'other/repo'],
    httpsHosts: ['example.org', 'pypi.org', 'files.pythonhosted.org'],
  })
})

it('preserves the saved policy for legacy drafts and allows it to be cleared explicitly', () => {
  const selected = {
    id: 'e',
    name: 'Env',
    image: 'node',
    repositories: [],
    httpsHosts: [],
    repositoryPolicy: '# saved',
  }
  const draft = environmentDraft(selected)
  delete draft.repositoryPolicy
  expect(environmentInput(draft, selected).repositoryPolicy).toBe('# saved')
  expect(environmentInput({ ...draft, repositoryPolicy: '' }, selected).repositoryPolicy).toBe('')
})
