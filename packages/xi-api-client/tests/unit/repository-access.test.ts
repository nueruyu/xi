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
   ]) {
    expect(access.propose(session.id, { ...proposal, ...change }, context)).toBeUndefined()
  }
  expect(
    access.propose(session.id, { ...proposal, repository: 'example/tools' }, context),
  ).toBe(false)
  expect(access.propose('another', proposal, context)).toBeUndefined()
  access.revoke(session.id, proposal)
  expect(access.propose(session.id, proposal, context)).toBeUndefined()
})

it('defaults unmanaged branch and PR writes and merges to deny', () => {
  const access = new MockRepositoryAccess()
  const context = { session, policy: { environment: '', session: '', inheritedHosts: [] } }
  const scope = {
    id: 'p', runId: 'r', repository: 'example/xi', commit: '', title: null,
    body: null, baseBranch: null,
  }
  expect(access.propose(session.id, { ...scope, action: 'push', branch: 'main' }, context)).toBe(false)
  expect(
    access.propose(session.id, { ...scope, action: 'pull_request_update', branch: '', number: 7 }, context),
  ).toBe(false)
  expect(
    access.propose(session.id, { ...scope, action: 'pull_request_merge', branch: '', number: 7 }, context),
  ).toBe(false)
})
