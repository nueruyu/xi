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

it('accepts later instructions while a run is active and applies them in order', async () => {
  const gateway = new MockSessionGateway(new MockEnvironmentGateway())
  const { id } = await gateway.createSession('preview', 'Workbench')
  await gateway.sendMessage(id, 'Inspect the repository')
  await gateway.sendMessage(id, 'Open a pull request', 'pull_request')
  expect((await gateway.getSession(id)).runs.map((run) => run.status)).toEqual(['running', 'queued'])
  await vi.advanceTimersToNextTimerAsync()
  expect((await gateway.getSession(id)).runs.map((run) => run.status)).toEqual(['completed', 'running'])
  await vi.advanceTimersToNextTimerAsync()
  const detail = await gateway.getSession(id)
  expect(detail.runs.map((run) => run.status)).toEqual(['completed', 'completed'])
  expect(detail.events.find((event) => event.kind === 'pull_request')?.runId).toBe(detail.runs[1].id)
})
