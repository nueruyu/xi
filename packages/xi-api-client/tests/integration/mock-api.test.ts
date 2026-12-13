import { afterEach, beforeEach, expect, it, vi } from 'vitest'

import { createMockXiApi } from '../../src/mock/index.js'

beforeEach(() => {
  const values = new Map<string, string>()
  vi.useFakeTimers()
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => values.get(key) ?? null,
    setItem: (key: string, value: string) => values.set(key, value),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

it('lists sessions by latest activity and preserves the order after restart', async () => {
  const api = createMockXiApi()
  vi.setSystemTime(new Date('2026-01-01T00:00:00Z'))
  const { session: older } = await api.sessions.createSession({ environment_id: 'preview' })
  vi.setSystemTime(new Date('2026-01-01T00:01:00Z'))
  const { session: newer } = await api.sessions.createSession({ environment_id: 'preview' })
  const sessionIds = async () => (await api.sessions.listSessions()).sessions.map(({ id }) => id)
  expect(await sessionIds()).toEqual([newer.id, older.id])

  vi.setSystemTime(new Date('2026-01-01T00:02:00Z'))
  const { run } = await api.runs.sendMessage(older.id, {
    prompt: 'Resume work',
    model_profile: 'high',
  })
  expect(await sessionIds()).toEqual([older.id, newer.id])
  await api.history.getSession(newer.id)
  expect(await sessionIds()).toEqual([older.id, newer.id])

  vi.setSystemTime(new Date('2026-01-01T00:03:00Z'))
  await api.sessions.renameSession(newer.id, { title: 'Renamed' })
  expect(await sessionIds()).toEqual([newer.id, older.id])
  const restarted = createMockXiApi()
  expect(await restarted.runs.getSessionRun(older.id, run.id)).toMatchObject({
    model_profile: 'high',
    status: 'interrupted',
  })
  expect((await restarted.sessions.listSessions()).sessions.map(({ id }) => id)).toEqual([
    newer.id,
    older.id,
  ])
})

it('keeps a run queued while a session policy is saved', async () => {
  const api = createMockXiApi()
  const {
    session: { id },
  } = await api.sessions.createSession({ environment_id: 'preview', title: 'Concurrent writes' })
  const policy = api.environmentConfig.saveSessionConfig(id, { session: '# changed' })
  const { run } = await api.runs.sendMessage(id, { prompt: 'Inspect the repository' })
  await policy
  expect((await api.environmentConfig.getSessionConfig(id)).session).toBe('# changed')
  expect((await api.history.getSession(id)).runs.map((item) => item.id)).toContain(run.id)
})

it('accepts later instructions while a run is active and applies them in order', async () => {
  const api = createMockXiApi()
  const {
    session: { id },
  } = await api.sessions.createSession({ environment_id: 'preview', title: 'Workbench' })
  await api.runs.sendMessage(id, { prompt: 'Inspect the repository' })
  await api.runs.sendMessage(id, { prompt: 'Open a pull request' })
  expect((await api.history.getSession(id)).runs.map((run) => run.status)).toEqual([
    'running',
    'queued',
  ])
  await vi.advanceTimersToNextTimerAsync()
  expect((await api.history.getSession(id)).runs.map((run) => run.status)).toEqual([
    'completed',
    'running',
  ])
  await vi.advanceTimersToNextTimerAsync()
  const { pending } = await api.publications.publicationApprovals(id)
  expect(pending).toHaveLength(1)
  expect(
    (await api.history.getSession(id)).events.some((event) => event.kind === 'pull_request'),
  ).toBe(false)
  expect(pending[0].action).toBe('push')
  await api.publications.decidePublication(id, pending[0].id, { decision: 'once' })
  const [pr] = (await api.publications.publicationApprovals(id)).pending
  expect(pr.action).toBe('pull_request')
  await api.publications.decidePublication(id, pr.id, { decision: 'session' })
  expect((await api.publications.publicationApprovals(id)).grants).toHaveLength(1)
  const restarted = createMockXiApi()
  expect((await restarted.publications.publicationApprovals(id)).grants).toEqual([])
  const detail = await api.history.getSession(id)
  expect(detail.runs.map((run) => run.status)).toEqual(['completed', 'completed'])
  expect(detail.events.some((event) => event.kind === 'pull_request')).toBe(false)
  expect(detail.events.some((event) => event.kind === 'pushed')).toBe(false)
  expect(
    detail.events.find((event) => event.kind === 'text' && event.text.includes('/pull/1'))?.run_id,
  ).toBe(detail.runs[1].id)
})

it.each([
  { decision: 'once', nextAction: 'pull_request' },
  { decision: 'deny', nextAction: 'push' },
] as const)('restores the remote head after a $decision decision', async ({ decision, nextAction }) => {
  const api = createMockXiApi()
  const { session } = await api.sessions.createSession({ environment_id: 'preview' })
  await api.runs.sendMessage(session.id, { prompt: 'Push changes' })
  await vi.advanceTimersToNextTimerAsync()
  const [push] = (await api.publications.publicationApprovals(session.id)).pending
  expect(push.action).toBe('push')
  await api.publications.decidePublication(session.id, push.id, { decision })

  const restarted = createMockXiApi()
  await restarted.runs.sendMessage(session.id, { prompt: 'Open a pull request' })
  await vi.advanceTimersToNextTimerAsync()
  const [pending] = (await restarted.publications.publicationApprovals(session.id)).pending
  expect(pending.action).toBe(nextAction)
})

it('replays normalized queued instructions and follow-ups only once', async () => {
  const api = createMockXiApi()
  const {
    session: { id },
  } = await api.sessions.createSession({ environment_id: 'preview', title: 'Instruction replay' })
  const { run: queued } = await api.runs.sendMessage(id, {
    prompt: 'Inspect\n',
    submission_id: 'first',
  })
  expect(
    (await api.runs.sendMessage(id, { prompt: 'Inspect', submission_id: 'first' })).run.id,
  ).toBe(queued.id)
  await api.runs.sendFollowUp(id, queued.id, {
    prompt: '  Check status\n',
    submission_id: 'second',
  })
  await api.runs.sendFollowUp(id, queued.id, { prompt: 'Check status', submission_id: 'second' })
  const { runs } = await api.history.getSession(id)
  expect(runs).toHaveLength(1)
  expect(runs[0].prompt).toBe('Inspect')
  expect(runs[0].follow_ups.map((input) => input.prompt)).toEqual(['Check status'])
})

it('uses the same session history wire fields for reads and the live stream', async () => {
  const { sessions, history, runs } = createMockXiApi()
  const { session } = await sessions.createSession({ environment_id: 'preview', title: 'History' })
  const first = await runs.sendMessage(session.id, { prompt: 'First run' })
  await vi.advanceTimersToNextTimerAsync()
  const second = await runs.sendMessage(session.id, { prompt: 'Second run' })

  const limited = await history.getRunPage(session.id)
  expect(session.environment_id).toBe('preview')
  expect(limited.run_page_start.covered_run_ids).toEqual([first.run.id, second.run.id])
  expect(
    limited.events.some((event) => event.run_id === second.run.id && event.kind === 'completed'),
  ).toBe(false)

  const after = limited.run_page_start.live_resume_cursor
  const onActivity = vi.fn()
  const onOpen = vi.fn()
  const onSummaryUpdated = vi.fn()
  const close = history.streamEvents(
    session.id,
    { cursor: after },
    { onActivity, onOpen, onSummaryUpdated },
  )
  await vi.advanceTimersToNextTimerAsync()
  close()
  expect(onOpen).toHaveBeenCalledOnce()
  expect(onSummaryUpdated.mock.calls).toEqual([[second.run.id], [null]])
  expect(onActivity).toHaveBeenCalledWith(
    expect.objectContaining({ run_id: second.run.id, kind: 'completed' }),
  )
})

it('previews inherited session configuration without changing the saved draft', async () => {
  const api = createMockXiApi()
  const { session } = await api.sessions.createSession({ environment_id: 'preview' })
  const result = await api.environmentConfig.previewSessionConfig(session.id, {
    text: '',
    edits: [
      {
        op: 'set',
        path: ['network', 'allowed_https_hosts', 'add'],
        value: ['docs.example.org'],
      },
    ],
  })
  expect(result.resolution.network.effective_hosts).toContain('docs.example.org')
  expect(result.resolution.network.hosts).toContainEqual({
    host: 'docs.example.org',
    source: 'session',
    allowed: true,
  })
  expect((await api.environmentConfig.getSessionConfig(session.id)).session).toBe('')
})

it('records model requests separately from Activity IDs and reads one request', async () => {
  const api = createMockXiApi()
  const { session } = await api.sessions.createSession({ environment_id: 'preview' })
  await api.runs.sendMessage(session.id, { prompt: 'Inspect' })
  await vi.advanceTimersToNextTimerAsync()
  const { events } = await api.history.getSession(session.id)
  const requests = events.filter(({ kind }) => kind === 'inference_started')
  expect(requests).toHaveLength(2)
  expect(requests.map(({ activity_id }) => activity_id)).toEqual([1, 1])
  expect(requests.map(({ model_request_id }) => model_request_id)).toEqual(
    requests.map(({ id }) => id),
  )
  const selected = await api.history.listActivity(session.id, {
    model_request_id: requests[0].id,
  })
  expect(selected.events.map(({ kind }) => kind)).toEqual([
    'inference_started',
    'inference_finished',
  ])
  const call = events.find(({ kind }) => kind === 'tool_call')
  expect(call?.model_request_id).toBe(requests[0].id)
})
