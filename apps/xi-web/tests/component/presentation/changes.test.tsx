// @vitest-environment jsdom

import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CopyProvider } from 'coding-agent-ui'
import { useLiveHistory } from '@/application/history'
import { toHistoryRecord, toRun } from '@/application/api-mapping'
import { buildRunHistories, type HistoryRecord } from '@/domain/history'
import type { Run } from '@/domain/run'
import { SessionChanges } from '@/presentation/sessions/session-changes'
import { useChangeSelection } from '@/presentation/sessions/use-change-selection'
import { RunHistoryView } from '@/presentation/sessions/run-history-view'
import { queryTest, testApi } from '../../query-test'
import { wireEvent, wireRun, wireSession } from '../../api-fixtures'

const emptyRuns: readonly Run[] = []
const emptyEvents: readonly HistoryRecord[] = []
const repository = 'example/one'
const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard')

afterEach(() => {
  if (clipboardDescriptor) Object.defineProperty(navigator, 'clipboard', clipboardDescriptor)
  else Reflect.deleteProperty(navigator, 'clipboard')
})

function patchFor(file: string) {
  return (
    'diff --git a/' +
    file +
    ' b/' +
    file +
    '\n--- a/' +
    file +
    '\n+++ b/' +
    file +
    '\n@@ -1 +1 @@\n-return 1\n+return 2\n'
  )
}

function Changes({ open }: { open: boolean }) {
  const history = useLiveHistory('s')
  const selection = useChangeSelection(
    's',
    history.data?.runs ?? emptyRuns,
    history.data?.events ?? emptyEvents,
    1,
    false,
  )
  return open ? (
    <CopyProvider>
      <SessionChanges sessionId="s" selection={selection} activeRun={false} />
    </CopyProvider>
  ) : null
}

it('does not fetch a deferred patch until review and reuses it after reopening the pane', async () => {
  const detail = vi.fn(() =>
    Response.json({
      session: wireSession,
      runs: [],
      events: [{ ...wireEvent(42, 'diff'), text: '', detail: 'deferred', repository }],
    }),
  )
  const patch = vi.fn(() => Response.json(patchFor('demo.py')))
  const api = testApi((url) => {
    if (url.pathname.endsWith('/patches/42')) return patch()
    if (url.pathname.endsWith('/sessions/s')) {
      expect(url.searchParams.get('compact')).toBe('true')
      return detail()
    }
    throw new Error('Unexpected request: ' + url)
  })
  const stream = vi.fn(() => () => {})
  api.history.streamEvents = stream
  const { Wrapper } = queryTest(api)
  const { rerender } = render(<Changes open={false} />, { wrapper: Wrapper })
  await waitFor(() => expect(stream).toHaveBeenCalledTimes(1))
  expect(patch).not.toHaveBeenCalled()
  for (let i = 0; i < 2; i++) {
    rerender(<Changes open />)
    const diff = await screen.findByLabelText('Diff for demo.py')
    expect(diff.textContent).toContain('+return 2')
    rerender(<Changes open={false} />)
  }
  expect(detail).toHaveBeenCalledTimes(1)
  expect(patch).toHaveBeenCalledTimes(1)
})

it('renders renamed and modified files separately and opens only the selected file', async () => {
  const patch = [
    'diff --git a/old file.py b/new file.py',
    'similarity index 100%',
    'rename from old file.py',
    'rename to new file.py',
    patchFor('src/main.py'),
  ].join('\n')
  const api = testApi((url) => {
    if (url.pathname.endsWith('/sessions/s')) {
      return Response.json({
        session: wireSession,
        runs: [],
        events: [{ ...wireEvent(1, 'diff'), text: patch, repository }],
      })
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const { Wrapper } = queryTest(api)
  render(<Changes open />, { wrapper: Wrapper })
  const rename = (await screen.findByText('new file.py')).closest('details')!
  const source = screen.getByText('src/main.py').closest('details')!
  expect(rename.open).toBe(false)
  expect(source.open).toBe(false)
  source.open = true
  fireEvent(source, new Event('toggle'))
  const diff = await screen.findByLabelText('Diff for src/main.py')
  await waitFor(() => expect(diff.querySelector('.add .hljs-keyword')?.textContent).toBe('return'))
  expect(diff.querySelector('.remove .hljs-number')?.textContent).toBe('1')
  expect(diff.textContent).toContain('+return 2')
  expect(diff.textContent).toContain('-return 1')
  expect(rename.open).toBe(false)
  expect(rename.querySelector('pre')).toBeNull()
})

it('switches between individual run snapshots and cumulative workspace changes', () => {
  const runs = ['old', 'one', 'all'].map((id) => toRun(wireRun(id, 'completed')))
  const events = [
    { ...wireEvent(1, 'diff'), run_id: 'old', text: patchFor('old.txt') },
    { ...wireEvent(2, 'diff'), run_id: 'one', text: patchFor('one.py') },
    { ...wireEvent(3, 'run_diff'), run_id: 'one', text: '', detail: 'workspace' },
    { ...wireEvent(4, 'diff'), run_id: 'all', text: patchFor('all.py') },
    { ...wireEvent(5, 'run_diff'), run_id: 'all', text: '' },
  ].map((event) => toHistoryRecord({ ...event, repository }))
  const api = testApi(() => {
    throw new Error('Unexpected request')
  })
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(() => useChangeSelection('s', runs, events, 1, false), {
    wrapper: Wrapper,
  })
  expect(result.current.scopes.map((scope) => scope.shortLabel)).toEqual([
    'Workspace since session start',
    'Run 3',
    'Run 2',
  ])
  act(() => result.current.select('one'))
  expect(result.current.diffs.get(repository)?.text).toBe(patchFor('one.py'))
  act(() => result.current.select('all'))
  expect(result.current.diffs.get(repository)?.text).toBe('')
  act(() => result.current.select(''))
  expect(result.current.diffs.get(repository)?.text).toBe(patchFor('all.py'))
})

it('copies original instructions, Markdown, code and the full patch rather than rendered text', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
  const run = toRun({ ...wireRun('r', 'completed'), prompt: 'Please **review**.' })
  const code = '  print("hi")\n\n  return 1\n'
  const answer = 'Updated the parser.\n\n```python\n' + code + '```'
  const patch =
    'diff --git a/code.py b/code.py\n--- a/code.py\n+++ b/code.py\n@@ -0,0 +1,240 @@\n' +
    Array.from({ length: 240 }, (_, i) => '+line ' + (i + 1)).join('\n') +
    '\n'
  const events = [
    { ...wireEvent(1, 'text'), text: answer, output_id: 'message' },
    { ...wireEvent(2, 'diff'), text: patch, repository },
    { ...wireEvent(3, 'completed'), text: '' },
  ]
  const api = testApi((url) => {
    if (url.pathname.endsWith('/sessions/s')) {
      return Response.json({ session: wireSession, runs: [], events })
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const records = buildRunHistories(events.map(toHistoryRecord)).get('r')!
  const { Wrapper } = queryTest(api)
  render(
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
        actions={{ cancelling: false, deleting: false, focusComposer: vi.fn() }}
      />
      <Changes open />
    </CopyProvider>,
    { wrapper: Wrapper },
  )
  expect(await screen.findByLabelText('Diff for code.py')).toBeTruthy()
  expect(screen.queryByText('+line 240', { exact: true })).toBeNull()
  for (const [name, text] of [
    ['Copy instruction', run.prompt],
    ['Copy code', code],
    ['Copy message as Markdown', answer],
    ['Copy patch for code.py', patch],
  ]) {
    fireEvent.click(screen.getByRole('button', { name }))
    await waitFor(() => expect(writeText).toHaveBeenLastCalledWith(text))
  }
})
