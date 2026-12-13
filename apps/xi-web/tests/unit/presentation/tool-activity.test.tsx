import { expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { ReasoningActivityRow, ToolActivityRow } from '@/presentation/sessions/history-record-row'
import { toolActivity } from '@/presentation/sessions/tool-activity'
import { runActivityLabel } from '@/presentation/sessions/run-activity-label'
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
    <ToolActivityRow sessionId="s" event={timeout} status="running" />,
  )
  expect(html).toContain('role="status"')
  expect(html).toContain('Tool failed · shell')
  expect(html).toContain(timeout.detail)
  expect(toolActivity({ ...call, result: timeout }, 'running')).toMatchObject({
    running: false,
    failed: true,
    state: 'Failed',
    failure: timeout.detail,
  })
})

it.each<[RunStatus, string]>([
  ['running', 'Waiting'],
  ['stopping', 'Waiting'],
  ['stopped', 'No result'],
  ['interrupted', 'No result'],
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
  expect(toolActivity({ ...call, progress }, 'interrupted')).toMatchObject({
    latestStdout: 'working',
    latestStderr: 'waiting',
  })
  const result = {
    ...activity(3, 'tool_result'),
    detail: '{"exit_code":1,"stdout":"out","stderr":"err"}',
  }
  expect(toolActivity({ ...call, result, progress }, 'stopping')).toMatchObject({
    state: 'Exit 1',
    failure: null,
    failed: false,
    command: 'git status',
    processOutput: { code: 1, stdout: 'out', stderr: 'err' },
    latestStdout: undefined,
  })
  expect(elapsedLabel('2026-01-01T00:00:00Z', Date.parse('2026-01-01T00:01:09Z'))).toBe('1m 9s')
})

it.each([
  ['tool_cancelled', 'Cancelled'],
  ['tool_interrupted', 'Interrupted'],
])('preserves %s as the tool outcome', (kind, state) => {
  const outcome = { ...timeout, kind }
  expect(toolActivity({ ...call, result: outcome }, 'running')).toMatchObject({
    state,
    running: false,
    failed: false,
  })
})

it('distinguishes acceptance from the start of an individual tool', () => {
  const started = { ...call, kind: 'tool_started', toolState: 'running' as const }
  expect(toolActivity(call, 'running')).toMatchObject({ state: 'Waiting', running: false })
  expect(toolActivity({ ...call, started }, 'running')).toMatchObject({
    state: 'Running',
    running: true,
  })
  const result = { ...call, kind: 'future_terminal_event', toolState: 'cancelled' as const }
  expect(toolActivity({ ...call, result }, 'running')).toMatchObject({
    state: 'Cancelled',
    running: false,
  })
})

it('uses the same call counts before and after loading archived activity', () => {
  const unmatched = { ...call, result: activity(2, 'tool_result') }
  const failed = { ...call, id: 3, result: timeout }
  const interrupted = { ...call, id: 4, result: activity(5, 'tool_interrupted') }
  const archived = { calls: 3, failed: 1, interrupted: 1, cancelled: 0 }
  const label = 'Activity · 3 tool calls · 1 failed · 1 interrupted'
  expect(runActivityLabel([unmatched, failed, interrupted], 'interrupted')).toBe(label)
  expect(runActivityLabel([], 'interrupted', archived)).toBe(label)
})

it('indicates current calls independently of terminal outcomes', () => {
  const running = { ...call, started: activity(2, 'tool_started') }
  const waiting = { ...call, id: 3 }
  expect(
    runActivityLabel([running, waiting], 'running', undefined, {
      runId: 'r',
      kind: 'tool',
      toolName: 'shell',
      text: '',
    }),
  ).toBe('Activity · 2 tool calls · 1 running · 1 waiting · Preparing shell')
})

it('counts reasoning separately from tools and shows an excerpt when collapsed', () => {
  const reasoning = { ...activity(2, 'reasoning'), text: 'Inspect the workspace.\nMore details.' }
  expect(runActivityLabel([call, reasoning], 'completed')).toBe(
    'Activity · 1 reasoning step · 1 tool call',
  )
  expect(runActivityLabel([reasoning], 'completed')).toBe('Activity · 1 reasoning step')
  const html = renderToStaticMarkup(
    <ReasoningActivityRow text={reasoning.text} disclosureId="r-reasoning-0" />,
  )
  expect(html).toContain('Inspect the workspace. More details.')
  expect(html).not.toContain('tool-details')
})
