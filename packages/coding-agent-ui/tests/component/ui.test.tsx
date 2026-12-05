// @vitest-environment jsdom

import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { CopyButton, CopyProvider, FileDiffs, ResizeHandle, TabbedPane } from '../../src/index.js'

const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard')

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  if (clipboardDescriptor) Object.defineProperty(navigator, 'clipboard', clipboardDescriptor)
  else Reflect.deleteProperty(navigator, 'clipboard')
})

function mockClipboard(writeText: (text: string) => Promise<void>) {
  Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText } })
}

it('commits bounded keyboard resize values for either side', () => {
  const commit = vi.fn()
  const props = {
    min: 200,
    max: 400,
    onResize: vi.fn(),
    onCommit: commit,
    onCancel: vi.fn(),
  }
  const { rerender } = render(<ResizeHandle {...props} side="end" value={300} />)
  const handle = screen.getByRole('separator')
  fireEvent.keyDown(handle, { key: 'ArrowLeft' })
  fireEvent.keyDown(handle, { key: 'Home' })
  fireEvent.keyDown(handle, { key: 'End' })
  expect(commit.mock.calls).toEqual([[316], [200], [400]])
  rerender(<ResizeHandle {...props} side="start" value={395} />)
  fireEvent.keyDown(handle, { key: 'ArrowRight' })
  fireEvent.keyDown(handle, { key: 'ArrowLeft' })
  fireEvent.keyDown(handle, { key: 'Escape' })
  expect(commit.mock.calls.slice(3)).toEqual([[400], [379]])
})

it('routes tab, expand and close requests and keeps retained tab content', async () => {
  const change = vi.fn()
  const expand = vi.fn()
  const close = vi.fn()
  const props = {
    id: 'details',
    label: 'Details',
    open: true,
    tabs: [
      { value: 'changes', label: 'Changes', content: <p>File changes</p> },
      { value: 'notes', label: 'Notes', content: <input aria-label="Notes" />, keepMounted: true },
    ],
    onChange: change,
    onToggleExpanded: expand,
    onClose: close,
    expandLabel: 'Expand details',
    closeLabel: 'Close details',
  }
  const { rerender } = render(<TabbedPane {...props} value="changes" expanded={false} />)
  fireEvent.click(screen.getByRole('tab', { name: 'Notes' }))
  expect(change).toHaveBeenCalledWith('notes')
  rerender(<TabbedPane {...props} value="notes" expanded={false} />)
  const notes = await screen.findByRole<HTMLInputElement>('textbox', { name: 'Notes' })
  fireEvent.change(notes, { target: { value: 'Keep this' } })
  rerender(<TabbedPane {...props} value="changes" expanded={false} />)
  expect(screen.queryByRole('textbox', { name: 'Notes' })).toBeNull()
  rerender(<TabbedPane {...props} value="notes" expanded={false} />)
  expect(screen.getByRole<HTMLInputElement>('textbox', { name: 'Notes' }).value).toBe('Keep this')
  fireEvent.click(screen.getByRole('button', { name: 'Expand details' }))
  expect(expand).toHaveBeenCalledTimes(1)
  rerender(<TabbedPane {...props} value="notes" expanded />)
  expect(screen.getByRole('button', { name: 'Restore split view' })).toBeTruthy()
  fireEvent.keyDown(notes, { key: 'Escape' })
  expect(close).toHaveBeenCalledTimes(1)
})

it('copies exact text and announces success', async () => {
  const writeText = vi.fn().mockResolvedValue(undefined)
  mockClipboard(writeText)
  render(
    <CopyProvider>
      <CopyButton label="Copy result" text="Exact source" />
    </CopyProvider>,
  )
  const button = screen.getByRole('button', { name: 'Copy result' })
  fireEvent.click(button)
  await waitFor(() => expect(within(button).getByRole('status').textContent).toBe('Copied'))
  expect(writeText).toHaveBeenCalledExactlyOnceWith('Exact source')
})

it('offers the exact text for manual copy when writing fails', async () => {
  const writeText = vi.fn().mockRejectedValue(new Error('Clipboard unavailable'))
  mockClipboard(writeText)
  render(
    <CopyProvider>
      <CopyButton label="Copy result" text="Exact source" />
    </CopyProvider>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Copy result' }))
  const dialog = within(await screen.findByRole('dialog', { name: 'Copy manually' }))
  expect(dialog.getByRole<HTMLTextAreaElement>('textbox', { name: 'Text to copy' }).value).toBe(
    'Exact source',
  )
})

it('pages a diff and navigates matches, including no-match and wraparound states', async () => {
  const patch = [
    'diff --git a/sample.txt b/sample.txt',
    'new file mode 100644',
    '--- /dev/null',
    '+++ b/sample.txt',
    '@@ -0,0 +1,230 @@',
    ...Array.from({ length: 230 }, (_, index) =>
      index === 5 ? '+needle one' : index === 220 ? '+needle two' : '+line ' + (index + 1),
    ),
    '',
  ].join('\n')
  // jsdom has no layout: the existing browser tests check geometry and real scrolling.
  const bounds = Range.prototype.getBoundingClientRect
  Range.prototype.getBoundingClientRect = () => new DOMRect()
  try {
    render(
      <CopyProvider>
        <FileDiffs patch={patch} />
      </CopyProvider>,
    )
    const diff = screen.getByLabelText('Diff for sample.txt')
    const search = screen.getByRole('searchbox', { name: 'Find a line in sample.txt' })
    diff.scrollTo = vi.fn()
    expect(diff.textContent).toContain('needle one')
    expect(diff.textContent).not.toContain('needle two')
    fireEvent.change(search, { target: { value: 'needle' } })
    expect(screen.getByText(/1 of 2/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Previous matching line' }))
    expect(screen.getByText(/2 of 2/)).toBeTruthy()
    expect(diff.textContent).toContain('needle two')
    fireEvent.keyDown(search, { key: 'Enter' })
    expect(screen.getByText(/1 of 2/)).toBeTruthy()
    fireEvent.change(search, { target: { value: 'no-such-line' } })
    expect(screen.getByText('No matching lines')).toBeTruthy()
    fireEvent.change(search, { target: { value: '' } })
    expect(diff.textContent).not.toContain('needle two')
    fireEvent.click(screen.getByRole('button', { name: 'Show more lines' }))
    await waitFor(() => expect(diff.textContent).toContain('needle two'))
  } finally {
    cleanup()
    Range.prototype.getBoundingClientRect = bounds
  }
})
