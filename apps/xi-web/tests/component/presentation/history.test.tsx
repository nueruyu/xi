// @vitest-environment jsdom

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { CopyProvider } from 'coding-agent-ui'
import { InstructionComposerStoreProvider } from '@/application/run'
import { createBrowserInstructionComposerStore } from '@/infrastructure/instructions'
import { toHistoryRecord, toRun } from '@/application/api-mapping'
import { buildRunHistories, type RunHistory, type ToolHistorySummary } from '@/domain/history'
import type { GenerationPreview, RunStatus } from '@/domain/run'
import { RunHistoryView } from '@/presentation/sessions/run-history-view'
import { HistoryFoldouts } from '@/presentation/sessions/history-foldouts'
import { queryTest, testApi } from '../../query-test'
import { wireEvent, wireRun } from '../../api-fixtures'

function toggle(summary: HTMLElement) {
  const details = summary.closest('details')!
  details.open = !details.open
  fireEvent(details, new Event('toggle'))
}

function runView(
  records: RunHistory,
  summary?: ToolHistorySummary,
  status: RunStatus = 'completed',
  preview: GenerationPreview | null = null,
  inspectInference?: (activityId: number) => void,
) {
  return (
    <RunHistoryView
      sessionId="s"
      run={toRun(wireRun('r', status))}
      number={1}
      waitingForResponse={false}
      openingWorkspace={false}
      records={records}
      toolSummary={summary}
      preview={preview}
      bodies={{ error: undefined, retry: vi.fn(), isLoading: () => false, request: vi.fn() }}
      actions={{
        cancelling: false,
        deleting: false,
        focusComposer: vi.fn(),
        inspect: vi.fn(),
        inspectInference,
        usage: vi.fn(),
      }}
    />
  )
}

function activityView(
  records: RunHistory,
  summary?: ToolHistorySummary,
  status: RunStatus = 'completed',
  preview: GenerationPreview | null = null,
  inspectInference?: (activityId: number) => void,
) {
  return (
    <CopyProvider>
      <HistoryFoldouts>
        {runView(records, summary, status, preview, inspectInference)}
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
          actions={{
            cancelling: false,
            deleting: false,
            focusComposer: vi.fn(),
            inspect: vi.fn(),
            usage: vi.fn(),
          }}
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
      <CopyProvider>
        <HistoryFoldouts>{visible && runView(records)}</HistoryFoldouts>
      </CopyProvider>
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
  const store = createBrowserInstructionComposerStore()
  render(
    <InstructionComposerStoreProvider value={store}>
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
          actions={{
            cancelling: false,
            deleting: false,
            focusComposer: focus,
            inspect: vi.fn(),
            usage: vi.fn(),
          }}
        />
      </CopyProvider>
    </InstructionComposerStoreProvider>,
    { wrapper: Wrapper },
  )
  expect(screen.getAllByRole('button', { name: 'Use in draft' })).toHaveLength(1)
  fireEvent.click(screen.getByRole('button', { name: 'Use in draft' }))
  expect(store.getSessionStore('s').getState().draft?.text).toBe(prompt)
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
    return activityView(records, undefined, 'running', streaming ? preview : null)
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

it('keeps the same assistant row from streaming through commit and completion', () => {
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  const first = { ...wireEvent(1, 'text'), text: 'Same', output_id: 'first' }
  const last = { ...wireEvent(2, 'text'), text: 'Same', output_id: 'last' }
  const complete = { ...wireEvent(3, 'completed'), text: '' }
  const preview: GenerationPreview = {
    runId: 'r',
    kind: 'text',
    toolName: null,
    text: 'Same',
    outputId: 'last',
  }
  const records = (events: (typeof first | typeof last | typeof complete)[]) =>
    buildRunHistories(events.map(toHistoryRecord)).get('r')!
  const { container, rerender } = render(
    activityView(records([first]), undefined, 'running', preview),
    { wrapper: Wrapper },
  )
  const row = container.querySelector('#output-last')
  expect(row).not.toBeNull()
  rerender(activityView(records([first, last]), undefined, 'running', preview))
  expect(container.querySelector('#event-2')).toBe(row)
  expect(screen.getAllByText('Same')).toHaveLength(2)
  rerender(activityView(records([first, last, complete]), undefined, 'completed'))
  expect(container.querySelector('#event-2')).toBe(row)
  expect(row?.classList.contains('assistant-text')).toBe(true)
  expect(container.querySelector('#event-1')?.classList.contains('assistant-text')).toBe(true)
  expect(screen.getAllByRole('button', { name: 'Copy message as Markdown' })).toHaveLength(2)
  expect(screen.getAllByText('Same')).toHaveLength(2)
})

it('renders the follow-up at delivery without splitting activity on acceptance', () => {
  const followUp = { id: 'f', prompt: 'Also test it', delivered: true }
  const run = toRun({ ...wireRun('r', 'completed'), follow_ups: [followUp] })
  const events = [
    { ...wireEvent(1, 'tool_call'), text: 'shell', tool_call_id: 'c', activity_id: 1 },
    { ...wireEvent(2, 'follow_up_accepted'), detail: 'f' },
    { ...wireEvent(3, 'reasoning'), text: 'Before delivery', activity_id: 1 },
    { ...wireEvent(4, 'follow_up_delivered'), detail: 'f' },
    {
      ...wireEvent(5, 'tool_result'),
      text: 'shell',
      tool_call_id: 'c',
      activity_id: 1,
    },
    { ...wireEvent(6, 'reasoning'), text: 'After delivery', activity_id: 2 },
    { ...wireEvent(7, 'text'), text: 'Progress report' },
    { ...wireEvent(8, 'tool_call'), text: 'shell', activity_id: 3 },
    { ...wireEvent(9, 'completed'), text: 'Done' },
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
          run={run}
          number={1}
          waitingForResponse={false}
          openingWorkspace={false}
          records={records}
          preview={null}
          bodies={{ error: undefined, retry: vi.fn(), isLoading: () => false, request: vi.fn() }}
          actions={{
            cancelling: false,
            deleting: false,
            focusComposer: vi.fn(),
            inspect: vi.fn(),
            usage: vi.fn(),
          }}
        />
      </HistoryFoldouts>
    </CopyProvider>,
    { wrapper: Wrapper },
  )
  const groups = container.querySelectorAll<HTMLElement>('[data-slot="run-activity"] > summary')
  expect([...groups].map((group) => group.textContent)).toEqual([
    'Activity · 1 reasoning step · 1 tool call',
    'Activity · 1 reasoning step',
    'Activity · 1 tool call',
  ])
  const before = Node.DOCUMENT_POSITION_FOLLOWING
  const instruction = screen.getByText('Also test it')
  const progress = screen.getByText('Progress report')
  expect(groups[0].compareDocumentPosition(instruction) & before).toBeTruthy()
  expect(instruction.compareDocumentPosition(groups[1]) & before).toBeTruthy()
  expect(groups[1].compareDocumentPosition(progress) & before).toBeTruthy()
  expect(progress.compareDocumentPosition(groups[2]) & before).toBeTruthy()
  expect(screen.getAllByText('Also test it')).toHaveLength(1)
  expect(screen.queryByText('Follow-up delivered')).toBeNull()
  expect(instruction.closest('#event-2')).toBeTruthy()
  toggle(groups[0])
  expect(screen.getByText('Done', { exact: true, selector: 'span' })).toBeTruthy()
})

it('keeps deferred groups in order and loads tools on expansion', async () => {
  const first = {
    ...wireEvent(1, 'tool_call'),
    text: 'shell',
    tool_call_id: 'a',
    activity_id: 1,
  }
  const note = { ...wireEvent(2, 'text'), text: 'Progress report' }
  const second = {
    ...wireEvent(3, 'tool_call'),
    text: 'shell',
    tool_call_id: 'b',
    activity_id: 2,
  }
  const result = { ...first, id: 4, kind: 'tool_error', detail: 'First failed' }
  const counts = { calls: 1, failed: 0, cancelled: 0, interrupted: 0 }
  const summary = {
    runId: 'r',
    throughEventId: 4,
    eventCount: 3,
    counts: { ...counts, calls: 2, failed: 1 },
    groups: [
      { id: 1, firstEventId: 1, counts: { ...counts, failed: 1 } },
      { id: 2, firstEventId: 3, counts },
    ],
  }
  const read = vi.fn(() => Response.json({ events: [first, second, result] }))
  const { Wrapper } = queryTest(testApi(read))
  const { container } = render(activityView([toHistoryRecord(note)], summary), { wrapper: Wrapper })
  const groups = container.querySelectorAll<HTMLElement>('[data-slot="run-activity"] > summary')
  const labels = ['Activity · 1 tool call · 1 failed', 'Activity · 1 tool call']
  expect([...groups].map((group) => group.textContent)).toEqual(labels)
  expect(read).not.toHaveBeenCalled()
  toggle(groups[0])
  expect(await screen.findByText('First failed')).toBeTruthy()
  expect([...groups].map((group) => group.textContent)).toEqual(labels)
  toggle(groups[1])
  expect(read).toHaveBeenCalledTimes(1)
})

it('collapses consecutive inference groups as one activity without an extra disclosure', () => {
  const { Wrapper } = queryTest(
    testApi(() => {
      throw new Error('Unexpected request')
    }),
  )
  const start = toHistoryRecord({
    ...wireEvent(1, 'inference_started'),
    activity_id: 1,
    model_request_id: 1,
    observed_at: '2026-01-01T12:00:00Z',
  })
  const end = toHistoryRecord({
    ...wireEvent(2, 'inference_finished'),
    activity_id: 1,
    model_request_id: 1,
    observed_at: '2026-01-01T12:00:02.500Z',
    text: 'completed',
  })
  const reasoning = toHistoryRecord({
    ...wireEvent(3, 'reasoning'),
    activity_id: 1,
    model_request_id: 1,
    text: 'Inspect the workspace.',
  })
  const next = { ...start, id: 4, modelRequestId: 4 }
  const records = [start, end, reasoning, next]
  const inspect = vi.fn()
  const view = (status: RunStatus) => activityView(records, undefined, status, null, inspect)
  const { container, rerender } = render(view('running'), { wrapper: Wrapper })
  const activities = container.querySelectorAll<HTMLElement>('[data-slot="run-activity"] > summary')
  expect(activities).toHaveLength(1)
  const activity = activities[0]
  expect(screen.queryByText('Inspect the workspace.')).toBeNull()
  expect(screen.getByLabelText('Activity in progress')).toBeTruthy()
  toggle(activity)
  expect(screen.getByText('Inspect the workspace.')).toBeTruthy()
  expect(screen.getByText('Inferring…')).toBeTruthy()
  expect(screen.queryByText('Inference', { exact: true })).toBeNull()
  expect(container.querySelectorAll('[data-slot="inference-group"]')).toHaveLength(2)
  expect(container.querySelector('details[data-slot="inference-group"]')).toBeNull()
  const buttons = screen.getAllByRole('button', { name: 'Inspect inference' })
  fireEvent.click(buttons[0])
  expect(inspect).toHaveBeenCalledWith(1)
  fireEvent.click(buttons[1])
  expect(inspect).toHaveBeenCalledWith(4)

  const step = container.querySelector<HTMLElement>('[data-slot="reasoning-step"] > summary')!
  toggle(step)
  expect(step.closest('details')?.open).toBe(true)
  toggle(activity)
  expect(container.querySelectorAll('[data-slot="inference-group"]')).toHaveLength(0)
  toggle(activity)
  expect(container.querySelectorAll('[data-slot="inference-group"]')).toHaveLength(2)
  expect(container.querySelector('[data-slot="reasoning-step"]')?.hasAttribute('open')).toBe(true)
  rerender(view('interrupted'))
  expect(screen.getByText('Inference interrupted')).toBeTruthy()
  expect(screen.queryByLabelText('Activity in progress')).toBeNull()
  toggle(activity)
  expect(activity.textContent).toContain('1 inference interrupted')
  expect(container.querySelectorAll('[data-slot="inference-group"]')).toHaveLength(0)
})
