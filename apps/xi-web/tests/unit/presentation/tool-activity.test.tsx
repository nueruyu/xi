import { expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { HistoryRecordRow } from '@/presentation/sessions/history-record-row'
import { toolActivity } from '@/presentation/sessions/tool-activity'
import { groupToolActivity } from '@/presentation/sessions/tool-activity-group'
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
    <HistoryRecordRow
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
    failure: 'err',
    failed: true,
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

it('groups adjacent successful reads while preserving messages and failures in place', () => {
  const read = { ...call, text: 'read_file', toolCallId: 'a', result: activity(2, 'tool_result') }
  const search = { ...read, id: 3, toolCallId: 'b', text: 'search_files' }
  const message = activity(5, 'text')
  const failure = { ...read, id: 6, toolCallId: 'c', result: timeout }
  expect(groupToolActivity([read, search, message, read, failure, search])).toEqual([
    { calls: [read, search] },
    message,
    { calls: [read] },
    failure,
    { calls: [search] },
  ])
})

it('groups completed edits and successful commands but keeps unsuccessful or unknown exits visible', () => {
  const edit = {
    ...call,
    text: 'apply_patch',
    toolCallId: 'edit',
    result: activity(2, 'tool_result'),
  }
  const shell = {
    ...call,
    toolCallId: 'cmd',
    result: { ...activity(4, 'tool_result'), detail: '{"exit_code":0,"stdout":"","stderr":""}' },
  }
  const failed = {
    ...shell,
    result: { ...shell.result, detail: '{"exit_code":1,"stdout":"","stderr":"failed"}' },
  }
  const unknown = { ...shell, result: activity(6, 'tool_result') }
  expect(groupToolActivity([edit, shell, failed, unknown])).toEqual([
    { calls: [edit, shell] },
    failed,
    unknown,
  ])
})
