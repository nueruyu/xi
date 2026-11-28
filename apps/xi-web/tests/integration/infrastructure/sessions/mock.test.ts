import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { MockEnvironmentGateway } from '@/infrastructure/environments'
import { MockSessionGateway } from '@/infrastructure/sessions'

beforeEach(() => {
  const values = new Map<string, string>()
  vi.useFakeTimers()
  vi.stubGlobal('window', { setTimeout: globalThis.setTimeout })
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('keeps a run queued while a repository policy is saved', async () => {
  const gateway = new MockSessionGateway(new MockEnvironmentGateway())
  const { id } = await gateway.createSession('preview', 'Concurrent writes')
  const policy = gateway.saveRepositoryPolicy(id, '# changed')
  const run = await gateway.sendMessage(id, 'Inspect the repository')
  await policy
  expect((await gateway.getRepositoryPolicy(id)).session).toBe('# changed')
  expect((await gateway.getSession(id)).runs.map((item) => item.id)).toContain(run.id)
})

it('accepts later instructions while a run is active and applies them in order', async () => {
  const gateway = new MockSessionGateway(new MockEnvironmentGateway())
  const { id } = await gateway.createSession('preview', 'Workbench')
  await gateway.sendMessage(id, 'Inspect the repository')
  await gateway.sendMessage(id, 'Open a pull request')
  expect((await gateway.getSession(id)).runs.map((run) => run.status)).toEqual([
    'running',
    'queued',
  ])
  await vi.advanceTimersToNextTimerAsync()
  expect((await gateway.getSession(id)).runs.map((run) => run.status)).toEqual([
    'completed',
    'running',
  ])
  await vi.advanceTimersToNextTimerAsync()
  const { pending } = await gateway.getPublicationApprovals(id)
  expect(pending).toHaveLength(1)
  expect((await gateway.getSession(id)).events.some((event) => event.kind === 'pull_request')).toBe(
    false,
  )
  expect(pending[0].action).toBe('push')
  await gateway.decidePublication(id, pending[0].id, 'once')
  const [pr] = (await gateway.getPublicationApprovals(id)).pending
  expect(pr.action).toBe('pull_request')
  await gateway.decidePublication(id, pr.id, 'once')
  const detail = await gateway.getSession(id)
  expect(detail.runs.map((run) => run.status)).toEqual(['completed', 'completed'])
  expect(detail.events.find((event) => event.kind === 'pull_request')?.runId).toBe(
    detail.runs[1].id,
  )
})

it('reuses a session grant only for its action and clears it when revoked or restarted', async () => {
  const environment = new MockEnvironmentGateway()
  const gateway = new MockSessionGateway(environment)
  const { id } = await gateway.createSession('preview', 'Publishing')
  await gateway.sendMessage(id, 'Open a pull request')
  await vi.advanceTimersToNextTimerAsync()
  const { pending, grants } = await gateway.getPublicationApprovals(id)
  expect(grants).toEqual([])
  await gateway.decidePublication(id, pending[0].id, 'once')
  const [pr] = (await gateway.getPublicationApprovals(id)).pending
  await gateway.decidePublication(id, pr.id, 'session')

  await gateway.sendMessage(id, 'Push the branch')
  await vi.advanceTimersToNextTimerAsync()
  const state = await gateway.getPublicationApprovals(id)
  expect(state.pending[0].action).toBe('push')
  expect(state.grants[0].action).toBe('pull_request')
  await gateway.decidePublication(id, state.pending[0].id, 'deny')

  await gateway.sendMessage(id, 'Open a pull request')
  await vi.advanceTimersToNextTimerAsync()
  expect((await gateway.getPublicationApprovals(id)).pending).toEqual([])
  expect(
    (await gateway.getSession(id)).events.filter((event) => event.kind === 'pull_request'),
  ).toHaveLength(2)
  expect((await new MockSessionGateway(environment).getPublicationApprovals(id)).grants).toEqual([])

  await gateway.revokePublication(id, state.grants[0])
  await gateway.sendMessage(id, 'Open a pull request')
  await vi.advanceTimersToNextTimerAsync()
  expect((await gateway.getPublicationApprovals(id)).pending).toHaveLength(1)
})
