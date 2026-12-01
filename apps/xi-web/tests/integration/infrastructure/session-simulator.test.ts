import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { MockEnvironmentGateway } from '@/infrastructure/environments'
import { createSessionSimulator } from '@/infrastructure/session-simulator'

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
  const gateway = createSessionSimulator(new MockEnvironmentGateway())
  const { id } = await gateway.sessions.createSession('preview', 'Concurrent writes')
  const policy = gateway.sessions.saveRepositoryPolicy(id, '# changed')
  const run = await gateway.runs.sendMessage(id, 'Inspect the repository')
  await policy
  expect((await gateway.sessions.getRepositoryPolicy(id)).session).toBe('# changed')
  expect((await gateway.history.getInitialSnapshot(id)).runs.map((item) => item.id)).toContain(
    run.id,
  )
})

it('accepts later instructions while a run is active and applies them in order', async () => {
  const gateway = createSessionSimulator(new MockEnvironmentGateway())
  const { id } = await gateway.sessions.createSession('preview', 'Workbench')
  await gateway.runs.sendMessage(id, 'Inspect the repository')
  await gateway.runs.sendMessage(id, 'Open a pull request')
  expect((await gateway.history.getInitialSnapshot(id)).runs.map((run) => run.status)).toEqual([
    'running',
    'queued',
  ])
  await vi.advanceTimersToNextTimerAsync()
  expect((await gateway.history.getInitialSnapshot(id)).runs.map((run) => run.status)).toEqual([
    'completed',
    'running',
  ])
  await vi.advanceTimersToNextTimerAsync()
  const { pending } = await gateway.publications.getPublicationApprovals(id)
  expect(pending).toHaveLength(1)
  expect(
    (await gateway.history.getInitialSnapshot(id)).events.some(
      (event) => event.kind === 'pull_request',
    ),
  ).toBe(false)
  expect(pending[0].action).toBe('push')
  await gateway.publications.decidePublication(id, pending[0].id, 'once')
  const [pr] = (await gateway.publications.getPublicationApprovals(id)).pending
  expect(pr.action).toBe('pull_request')
  await gateway.publications.decidePublication(id, pr.id, 'session')
  expect((await gateway.publications.getPublicationApprovals(id)).grants).toHaveLength(1)
  const restarted = createSessionSimulator(new MockEnvironmentGateway())
  expect((await restarted.publications.getPublicationApprovals(id)).grants).toEqual([])
  const detail = await gateway.history.getInitialSnapshot(id)
  expect(detail.runs.map((run) => run.status)).toEqual(['completed', 'completed'])
  expect(detail.events.find((event) => event.kind === 'pull_request')?.runId).toBe(
    detail.runs[1].id,
  )
})

it('replays normalized queued instructions and follow-ups only once', async () => {
  const gateway = createSessionSimulator(new MockEnvironmentGateway())
  const { id } = await gateway.sessions.createSession('preview', 'Instruction replay')
  const queued = await gateway.runs.sendMessage(id, 'Inspect\n', 'first')
  expect((await gateway.runs.sendMessage(id, 'Inspect', 'first')).id).toBe(queued.id)
  await gateway.runs.sendFollowUp(id, queued.id, '  Check status\n', 'second')
  await gateway.runs.sendFollowUp(id, queued.id, 'Check status', 'second')
  const { runs } = await gateway.history.getInitialSnapshot(id)
  expect(runs).toHaveLength(1)
  expect(runs[0].prompt).toBe('Inspect')
  expect(runs[0].followUps.map((input) => input.prompt)).toEqual(['Check status'])
})
