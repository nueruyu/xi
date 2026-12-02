import { expect, it } from 'vitest'
import { MockRepositoryAccess } from '../../src/mock/repository-access.js'
import type { StoredPublication, StoredSession } from '../../src/mock/models.js'

const session: StoredSession = {
  id: 's',
  title: 'Session',
  environmentId: 'env',
  environmentName: 'Tools',
  repositories: ['example/xi'],
  createdAt: 'today',
  deleting: false,
}

it('limits a grant to its session, operation, repository and branch until revoked', () => {
  const access = new MockRepositoryAccess()
  const proposal: StoredPublication = {
    id: 'p',
    runId: 'r',
    action: 'pull_request',
    repository: 'example/xi',
    branch: 'xi/session-s',
    commit: 'abc',
    title: null,
    body: null,
    baseBranch: 'main',
  }
  const context = { session, policy: { environment: '', session: '', inheritedHosts: [] } }
  expect(access.propose(session.id, proposal, context)).toBeUndefined()
  access.decide(session.id, proposal.id, 'session', context)
  expect(access.propose(session.id, { ...proposal, id: 'again' }, context)).toBe(true)
  for (const change of [
    { action: 'push' as const },
    { branch: 'next' },
    { repository: 'example/tools' },
  ]) {
    expect(access.propose(session.id, { ...proposal, ...change }, context)).toBeUndefined()
  }
  expect(access.propose('another', proposal, context)).toBeUndefined()
  access.revoke(session.id, proposal)
  expect(access.propose(session.id, proposal, context)).toBeUndefined()
})
