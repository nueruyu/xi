import { expect, it } from 'vitest'
import type { PublicationProposal } from '@/domain/publication'
import { MockRepositoryAccess } from '@/infrastructure/session-simulator/repository-access'
import { session } from '../../session-fixtures'

it('limits a grant to its session, operation, repository and branch until revoked', () => {
  const access = new MockRepositoryAccess()
  const proposal: PublicationProposal = {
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
