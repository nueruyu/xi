// @vitest-environment jsdom

import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CopyProvider } from 'coding-agent-ui'
import { useLiveHistory } from '@/application/history'
import { toHistoryRecord, toRun } from '@/application/api-mapping'
import { buildRunHistories } from '@/domain/history'
import { SessionChanges } from '@/presentation/sessions/session-changes'
import { RunHistoryView } from '@/presentation/sessions/run-history-view'
import { queryTest, testApi } from '../../query-test'
import { wireRunPage, wireEvent, wireRun, wireSession } from '../../api-fixtures'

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
  useLiveHistory('s')
  return open ? (
    <CopyProvider>
      <SessionChanges sessionId="s" runId={null} activeRun={false} />
    </CopyProvider>
  ) : null
}

it('does not fetch a deferred patch until review and reuses it after reopening the pane', async () => {
  const events = [{ ...wireEvent(42, 'diff'), text: '', detail: 'deferred', repository }]
  const detail = vi.fn(() =>
    Response.json(wireRunPage(wireSession, [wireRun('r', 'completed')], events)),
  )
  const patch = vi.fn(() => Response.json(patchFor('demo.py')))
  const api = testApi((url) => {
    if (url.pathname.endsWith('/patches/42')) return patch()
    if (url.pathname.endsWith('/changes')) return Response.json({ runs: [], events })
    if (url.pathname.endsWith('/run-page')) {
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
    const events = [{ ...wireEvent(1, 'diff'), text: patch, repository }]
    if (url.pathname.endsWith('/changes')) return Response.json({ runs: [], events })
    if (url.pathname.endsWith('/run-page')) {
      return Response.json(wireRunPage(wireSession, [wireRun('r', 'completed')], events))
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

it('switches between individual run snapshots and cumulative workspace changes', async () => {
  const events = [
    { ...wireEvent(1, 'diff'), run_id: 'old', text: patchFor('old.txt') },
    { ...wireEvent(2, 'diff'), run_id: 'one', text: patchFor('one.py') },
    { ...wireEvent(3, 'run_diff'), run_id: 'one', text: '', detail: 'workspace' },
    { ...wireEvent(4, 'diff'), run_id: 'all', text: patchFor('all.py') },
    { ...wireEvent(5, 'run_diff'), run_id: 'all', text: '' },
  ].map((event) => ({ ...event, repository }))
  const api = testApi((url) => {
    if (url.pathname.endsWith('/changes')) return Response.json({ runs: [], events })
    throw new Error('Unexpected request: ' + url)
  })
  const { Wrapper } = queryTest(api)
  function ScopedChanges({ runId }: { runId: string | null }) {
    return (
      <CopyProvider>
        <SessionChanges sessionId="s" runId={runId} activeRun={false} />
      </CopyProvider>
    )
  }
  const { rerender } = render(<ScopedChanges runId={null} />, { wrapper: Wrapper })
  expect(await screen.findByText('all.py', { exact: true })).toBeTruthy()
  rerender(<ScopedChanges runId="one" />)
  expect(screen.getByText('one.py', { exact: true })).toBeTruthy()
  expect(screen.queryByText('all.py', { exact: true })).toBeNull()
  rerender(<ScopedChanges runId="all" />)
  expect(screen.getByText('No changes.')).toBeTruthy()
  rerender(<ScopedChanges runId="old" />)
  expect(screen.getByText('No workspace changes have been recorded yet.')).toBeTruthy()
  expect(screen.queryByText('all.py', { exact: true })).toBeNull()
  rerender(<ScopedChanges runId={null} />)
  expect(screen.getByText('all.py', { exact: true })).toBeTruthy()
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
    if (url.pathname.endsWith('/changes')) return Response.json({ runs: [], events })
    if (url.pathname.endsWith('/run-page')) {
      return Response.json(wireRunPage(wireSession, [wireRun('r', 'completed')], events))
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
        actions={{
          cancelling: false,
          deleting: false,
          focusComposer: vi.fn(),
          inspect: vi.fn(),
          usage: vi.fn(),
        }}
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
