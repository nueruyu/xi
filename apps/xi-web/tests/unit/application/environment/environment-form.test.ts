import { expect, it } from 'vitest'
import { environmentDraft, environmentInput } from '@/application/environment/environment-form'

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
