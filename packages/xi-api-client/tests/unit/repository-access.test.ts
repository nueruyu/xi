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
  for (const change of [{ action: 'push' as const }, { branch: 'next' }]) {
    expect(access.propose(session.id, { ...proposal, ...change }, context)).toBeUndefined()
  }
  const unregistered = { ...proposal, repository: 'example/tools' }
  expect(access.propose(session.id, unregistered, context)).toBe(false)
  expect(access.propose('another', proposal, context)).toBeUndefined()
  access.revoke(session.id, proposal)
  expect(access.propose(session.id, proposal, context)).toBeUndefined()
})

it('defaults unmanaged branch and PR writes and merges to deny', () => {
  const access = new MockRepositoryAccess()
  const context = { session, policy: { environment: '', session: '', inheritedHosts: [] } }
  const scope = {
    id: 'p',
    runId: 'r',
    repository: 'example/xi',
    commit: '',
    title: null,
    body: null,
    baseBranch: null,
  }
  const push: StoredPublication = { ...scope, action: 'push', branch: 'main' }
  expect(access.propose(session.id, push, context)).toBe(false)
  for (const action of ['pull_request_update', 'pull_request_merge'] as const) {
    const proposal = { ...scope, action, branch: '', number: 7 }
    expect(access.propose(session.id, proposal, context)).toBe(false)
  }
})
