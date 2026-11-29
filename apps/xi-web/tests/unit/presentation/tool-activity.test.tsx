import { expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { ActivityRow } from '@/presentation/sessions/activity-row'
import { toolActivity } from '@/application/history/tool-activity'
import { elapsedLabel } from '@/presentation/sessions/format'
import { activity } from '../../session-fixtures'
import type { RunStatus } from '@/domain/run'

const call = { ...activity(1, 'tool_call'), text: 'shell', detail: '{"command":"git status"}' }
const timeout = {
  ...activity(2, 'tool_error'),
  text: 'shell',
  detail: 'guest command exceeded 120 seconds',
}

it('shows the shell error immediately while the run is still running', () => {
  const html = renderToStaticMarkup(
    <ActivityRow
      sessionId="s"
      event={timeout}
      status="running"
      loading={false}
      requestMessage={vi.fn()}
    />,
  )
  expect(html).toContain('role="status"')
  expect(html).toContain('Tool failed · shell')
  expect(html).toContain(timeout.detail)
  expect(toolActivity(call, 'running', timeout)).toMatchObject({
    running: false,
    failed: true,
    state: 'Failed',
    failure: timeout.detail,
  })
})

it.each<[RunStatus, string]>([
  ['running', 'Running'],
  ['stopping', 'Stopping'],
  ['stopped', 'Stopped'],
  ['interrupted', 'Interrupted'],
  ['queued', 'No result'],
  ['cancelled', 'No result'],
  ['completed', 'No result'],
  ['failed', 'No result'],
])('describes an unfinished tool in a %s run', (status, state) => {
  expect(toolActivity(call, status).state).toBe(state)
})

it('uses the exit result ahead of run status and progress', () => {
  const progress = {
    ...activity(2, 'tool_progress'),
    detail: '{"stdout":"working","stderr":"waiting"}',
  }
  expect(toolActivity(call, 'interrupted', undefined, progress)).toMatchObject({
    latestStdout: 'working',
    latestStderr: 'waiting',
  })
  const result = {
    ...activity(3, 'tool_result'),
    detail: '{"exit_code":1,"stdout":"out","stderr":"err"}',
  }
  expect(toolActivity(call, 'stopping', result, progress)).toMatchObject({
    state: 'Exit 1',
    failed: true,
    command: 'git status',
    processOutput: { code: 1, stdout: 'out', stderr: 'err' },
    latestStdout: undefined,
  })
  expect(elapsedLabel('2026-01-01T00:00:00Z', Date.parse('2026-01-01T00:01:09Z'))).toBe('1m 9s')
})

it('distinguishes a yielded command from an exit', () => {
  const result = {
    ...activity(2, 'tool_result'),
    detail: JSON.stringify({ session_id: 'job', stdout: 'progress', stderr: '' }),
  }
  expect(toolActivity(call, 'running', result)).toMatchObject({
    state: 'Continued in background',
    failed: false,
    processOutput: { sessionId: 'job', stdout: 'progress' },
  })
})
