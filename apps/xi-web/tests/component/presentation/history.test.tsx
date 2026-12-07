// @vitest-environment jsdom

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { CopyProvider } from 'coding-agent-ui'
import { InstructionDraftStoreProvider } from '@/application/run'
import { createBrowserInstructionDraftStore } from '@/infrastructure/instructions'
import { toHistoryRecord, toRun } from '@/application/api-mapping'
import { buildRunHistories, type RunHistory, type ToolHistorySummary } from '@/domain/history'
import { RunHistoryView } from '@/presentation/sessions/run-history-view'
import { HistoryFoldouts } from '@/presentation/sessions/history-foldouts'
import { RunActivity } from '@/presentation/sessions/run-activity'
import { queryTest, testApi } from '../../query-test'
import { wireEvent, wireRun } from '../../api-fixtures'

function toggle(summary: HTMLElement) {
  const details = summary.closest('details')!
  details.open = !details.open
  fireEvent(details, new Event('toggle'))
}

function activityView(
  records: RunHistory,
  summary?: ToolHistorySummary,
  status: 'interrupted' | 'completed' = 'completed',
) {
  return (
    <CopyProvider>
      <HistoryFoldouts>
        <RunActivity
          sessionId="s"
          runId="r"
          records={records}
          summary={summary}
          status={status}
          preview={null}
        />
      </HistoryFoldouts>
    </CopyProvider>
  )
}

it('loads deferred tool inputs and outputs only on expansion and retains their summaries', async () => {
  const call = {
    ...wireEvent(1, 'tool_call'),
    text: 'shell',
    tool_call_id: 'c',
    detail: JSON.stringify({ command: 'pytest' }),
  }
  const result = {
    ...call,
    id: 2,
    kind: 'tool_result',
    detail: '{"exit_code":9}',
    detail_deferred: true,
  }
  const patch = {
    ...call,
    id: 3,
    text: 'apply_patch',
    tool_call_id: 'p',
    detail_deferred: true,
    detail: JSON.stringify({ repository: 'example/demo' }),
  }
  const output = vi.fn(() =>
    Response.json({
      ...result,
      detail_deferred: false,
      detail: JSON.stringify({ exit_code: 9, stdout: 'Before failure', stderr: 'Test failed' }),
    }),
  )
  const input = vi.fn(() =>
    Response.json({
      ...patch,
      detail_deferred: false,
      detail: JSON.stringify({ repository: 'example/demo', patch: '+edited line' }),
    }),
  )
  const api = testApi((url) => {
    if (url.pathname.endsWith('/events/2')) return output()
    if (url.pathname.endsWith('/events/3')) return input()
    throw new Error('Unexpected request: ' + url)
  })
  const records = buildRunHistories([call, result, patch].map(toHistoryRecord)).get('r')!
  const { Wrapper } = queryTest(api)
  const { container } = render(activityView(records), { wrapper: Wrapper })
  toggle(container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!)
  const shell = screen.getByText('shell', { exact: true }).closest('summary')!
  const apply = screen.getByText('apply_patch', { exact: true }).closest('summary')!
  expect(shell.textContent).toContain('Exit 9')
  expect(apply.textContent).toContain('example/demo')
  expect(output).not.toHaveBeenCalled()
  expect(input).not.toHaveBeenCalled()
  for (let i = 0; i < 2; i++) {
    toggle(shell)
    expect(await screen.findByText('Test failed')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Copy stdout' })).toBeTruthy()
    toggle(shell)
    toggle(apply)
    expect(await screen.findByText(/edited line/)).toBeTruthy()
    toggle(apply)
  }
  expect(output).toHaveBeenCalledTimes(1)
  expect(input).toHaveBeenCalledTimes(1)
})

it('opens interrupted tool history on demand and retains its disclosure after retry', async () => {
  const call = {
    ...wireEvent(1, 'tool_call'),
    text: 'shell',
    tool_call_id: 'first',
    detail: '{"command":"first command"}',
  }
  const second = {
    ...call,
    id: 3,
    tool_call_id: 'second',
    detail: '{"command":"second command"}',
  }
  const results = [call, second].map((item, i) => ({
    ...item,
    kind: i === 0 ? 'tool_result' : 'tool_interrupted',
    id: i + 4,
    detail: '{"exit_code":0,"stdout":"Tool output"}',
  }))
  const reasoning = { ...wireEvent(2, 'reasoning'), text: 'Inspect the workspace.' }
  const cursors: string[] = []
  const api = testApi((url) => {
    if (!url.pathname.endsWith('/runs/r/tools')) throw new Error('Unexpected request: ' + url)
    expect(url.searchParams.get('through')).toBe('5')
    cursors.push(url.searchParams.get('cursor') ?? '')
    if (cursors.length === 1) return Response.json({ detail: 'Try again' }, { status: 503 })
    return Response.json({ events: [call, second, ...results] })
  })
  const records = buildRunHistories([toHistoryRecord(reasoning)]).get('r')!
  const summary = {
    runId: 'r',
    throughEventId: 5,
    eventCount: 4,
    counts: { calls: 2, failed: 0, cancelled: 0, interrupted: 1 },
  }
  const { Wrapper } = queryTest(api)
  const { container } = render(activityView(records, summary, 'interrupted'), { wrapper: Wrapper })
  const group = container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!
  const label = 'Activity · 1 reasoning step · 2 tool calls · 1 interrupted'
  expect(group.textContent).toBe(label)
  expect(cursors).toEqual([])
  toggle(group)
  expect(await screen.findByRole('alert')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Retry tool activity' }))
  await waitFor(() => expect(container.querySelectorAll('[data-activity-kind]')).toHaveLength(3))
  expect(group.textContent).toBe(label)
  expect(screen.getByText('first command')).toBeTruthy()
  expect(screen.getByText('Inspect the workspace.')).toBeTruthy()
  expect(screen.getByText('second command')).toBeTruthy()
  toggle(group)
  expect(container.querySelectorAll('[data-activity-kind]')).toHaveLength(0)
  toggle(group)
  expect(container.querySelectorAll('[data-activity-kind]')).toHaveLength(3)
  expect(cursors).toEqual(['0', '0'])
})

it('renders a report and exposes standalone tool arguments only when requested', () => {
  const events = [
    { ...wireEvent(1, 'tool_call'), text: 'shell', detail: 'git status' },
    { ...wireEvent(2, 'completed'), text: '# Result' },
  ]
  const records = buildRunHistories(events.map(toHistoryRecord)).get('r')!
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  const { container } = render(
    <CopyProvider>
      <HistoryFoldouts>
        <RunHistoryView
          sessionId="s"
          run={toRun(wireRun('r', 'completed'))}
          number={1}
          preview={null}
          openingWorkspace={false}
          waitingForResponse={false}
          records={records}
          bodies={{ error: undefined, retry: vi.fn(), isLoading: () => false, request: vi.fn() }}
          actions={{ cancelling: false, deleting: false, focusComposer: vi.fn() }}
        />
      </HistoryFoldouts>
    </CopyProvider>,
    { wrapper: Wrapper },
  )
  expect(screen.getByRole('heading', { name: 'Result' })).toBeTruthy()
  expect(screen.queryByText('git status')).toBeNull()
  toggle(container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!)
  toggle(screen.getByText('Tool call · shell').closest('summary')!)
  expect(screen.getByText('git status')).toBeTruthy()
})

it('keeps shell command, status and both output streams in the same disclosure', () => {
  const call = {
    ...wireEvent(1, 'tool_call'),
    text: 'shell',
    tool_call_id: 'c',
    detail: JSON.stringify({ command: 'python -m pytest', repository: 'example/xi' }),
  }
  const result = {
    ...call,
    id: 2,
    kind: 'tool_result',
    detail: JSON.stringify({ exit_code: 1, stdout: 'test_one FAILED', stderr: 'missing fixture' }),
  }
  const records = buildRunHistories([call, result].map(toHistoryRecord)).get('r')!
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  const { container } = render(activityView(records, undefined, 'interrupted'), {
    wrapper: Wrapper,
  })
  toggle(container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!)
  const shell = container.querySelector<HTMLElement>('[data-activity-kind="tool"]')!
  expect(shell.querySelector('summary')?.textContent).toContain('python -m pytest')
  expect(within(shell).getByText('Exit 1').hasAttribute('data-failed')).toBe(false)
  expect(shell.querySelectorAll('pre')).toHaveLength(0)
  toggle(shell.querySelector('summary')!)
  expect([...shell.querySelectorAll('pre')].map((item) => item.textContent)).toEqual([
    'python -m pytest',
    'test_one FAILED',
    'missing fixture',
  ])
  expect(within(shell).getByText('example/xi')).toBeTruthy()
})

it('restores an expanded tool disclosure when its run is unmounted and rendered again', () => {
  const event = toHistoryRecord({
    ...wireEvent(1, 'tool_call'),
    text: 'shell',
    detail: 'Saved output',
  })
  const records = buildRunHistories([event]).get('r')!
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  function History({ visible }: { visible: boolean }) {
    return (
      <HistoryFoldouts>
        {visible && (
          <RunActivity
            sessionId="s"
            runId="r"
            records={records}
            summary={undefined}
            status="completed"
            preview={null}
          />
        )}
      </HistoryFoldouts>
    )
  }
  const { container, rerender } = render(<History visible />, { wrapper: Wrapper })
  toggle(container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!)
  toggle(screen.getByText('Tool call · shell').closest('summary')!)
  expect(screen.getByText('Saved output')).toBeTruthy()
  rerender(<History visible={false} />)
  expect(screen.queryByText('Saved output')).toBeNull()
  rerender(<History visible />)
  expect(screen.getByText('Saved output')).toBeTruthy()
})

it('offers draft reuse only for undelivered instructions in an inactive run', () => {
  const prompt = 'Preserve **both**\nlines.'
  const run = toRun({
    ...wireRun('r', 'interrupted'),
    follow_ups: [
      { id: 'f', prompt, delivered: false },
      { id: 'g', prompt: 'Already received', delivered: true },
    ],
  })
  const events = ['f', 'g'].map((id, i) =>
    toHistoryRecord({ ...wireEvent(i + 1, 'follow_up_accepted'), detail: id }),
  )
  const records = buildRunHistories(events).get('r')!
  const focus = vi.fn()
  const request = vi.fn(() => {
    throw new Error('Unexpected request')
  })
  const { Wrapper } = queryTest(testApi(request))
  const store = createBrowserInstructionDraftStore()
  render(
    <InstructionDraftStoreProvider value={store}>
      <CopyProvider>
        <RunHistoryView
          sessionId="s"
          run={run}
          number={1}
          preview={null}
          openingWorkspace={false}
          waitingForResponse={false}
          records={records}
          bodies={{ error: undefined, retry: vi.fn(), isLoading: () => false, request: vi.fn() }}
          actions={{ cancelling: false, deleting: false, focusComposer: focus }}
        />
      </CopyProvider>
    </InstructionDraftStoreProvider>,
    { wrapper: Wrapper },
  )
  expect(screen.getAllByRole('button', { name: 'Use in draft' })).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Use in draft' }))
  expect(store.getSessionStore('s').getState()?.text).toBe(prompt)
  expect(focus).toHaveBeenCalledTimes(1)
  expect(request).not.toHaveBeenCalled()
})

it('keeps reasoning inside its activity group and preserves its disclosure on commit', () => {
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  const preview = {
    runId: 'r',
    kind: 'reasoning' as const,
    text: 'Inspect the workspace.',
    toolName: null,
  }
  function view(records: RunHistory, streaming: boolean) {
    return (
      <HistoryFoldouts>
        <RunActivity
          sessionId="s"
          runId="r"
          records={records}
          summary={undefined}
          status="running"
          preview={streaming ? preview : null}
        />
      </HistoryFoldouts>
    )
  }
  const { container, rerender } = render(view([], true), { wrapper: Wrapper })
  const group = container.querySelector<HTMLElement>('[data-slot="run-activity"] > summary')!
  expect(screen.queryByText(preview.text)).toBeNull()
  expect(screen.getByLabelText('Generating reasoning')).toBeTruthy()
  toggle(group)
  const step = container.querySelector<HTMLElement>('[data-slot="reasoning-step"] > summary')!
  toggle(step)
  const committed = toHistoryRecord({ ...wireEvent(7, 'reasoning'), text: preview.text })
  rerender(view([committed], false))
  expect(container.querySelector('[data-slot="reasoning-step"] > summary')).toBe(step)
  expect(step.closest('details')?.open).toBe(true)
  expect(screen.queryByLabelText('Generating reasoning')).toBeNull()
  toggle(group)
  rerender(view([committed], true))
  expect(container.querySelectorAll('[data-slot="reasoning-step"]')).toHaveLength(0)
})
