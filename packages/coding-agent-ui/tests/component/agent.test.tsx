// @vitest-environment jsdom

import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import {
  ActivityGroup,
  InferenceGroup,
  ApprovalCard,
  ApprovalList,
  AssistantMessage,
  Button,
  Composer,
  Dialog,
  ReviewDialog,
  RunControls,
  StreamingMessage,
  ToolActivity,
} from '../../src/index.js'

it('renders Markdown, math and diagrams in live reasoning', async () => {
  const text = '**Inspect** $x^2$\n\n$$\ny=2\n$$\n\n```mermaid\ngraph TD;A-->B\n```'
  const { container } = render(<StreamingMessage kind="reasoning" text={text} />)
  expect(container.querySelector('strong')?.textContent).toBe('Inspect')
  expect(container.querySelectorAll('.katex')).toHaveLength(2)
  expect(container.querySelector('.katex-display')).not.toBeNull()
  const diagram = await screen.findByAltText('Mermaid diagram', {}, { timeout: 3000 })
  expect(diagram.getAttribute('src')).toMatch(/^data:image\/svg\+xml,/)
})

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
})

const composerProps = {
  value: 'Update the project',
  onChange: vi.fn(),
  submitLabel: 'Start run',
  buttonLabel: 'Start run',
  shortcut: 'Ctrl+Enter',
  placeholder: 'Enter instruction',
}

it('rejects submission while disallowed and handles form and keyboard submission', () => {
  const submit = vi.fn()
  const { rerender } = render(<Composer {...composerProps} canSubmit={false} onSubmit={submit} />)
  const input = screen.getByRole<HTMLTextAreaElement>('textbox', { name: 'Instruction' })
  const button = screen.getByRole<HTMLButtonElement>('button', { name: 'Start run' })
  expect(button.disabled).toBe(true)
  fireEvent.click(button)
  fireEvent.keyDown(input, { key: 'Enter', ctrlKey: true })
  fireEvent.submit(input.form!)
  expect(submit).not.toHaveBeenCalled()

  rerender(<Composer {...composerProps} canSubmit onSubmit={submit} />)
  fireEvent.change(input, { target: { value: 'New instruction' } })
  expect(composerProps.onChange).toHaveBeenCalledWith('New instruction')
  fireEvent.click(button)
  fireEvent.keyDown(input, { key: 'Enter', ctrlKey: true })
  fireEvent.keyDown(input, { key: 'Enter', metaKey: true })
  expect(submit).toHaveBeenCalledTimes(3)
})

it('ignores composition, repeats and other shortcuts and routes follow-ups separately', () => {
  const submit = vi.fn()
  const followUp = vi.fn()
  const props = { ...composerProps, onSubmit: submit, onFollowUp: followUp }
  const { rerender } = render(<Composer {...props} canSubmit />)
  const input = screen.getByRole('textbox', { name: 'Instruction' })
  const shortcut = { key: 'Enter', ctrlKey: true }
  for (const modifiers of [
    { isComposing: true },
    { keyCode: 229 },
    { repeat: true },
    { shiftKey: true },
    { altKey: true },
  ]) {
    fireEvent.keyDown(input, { ...shortcut, ...modifiers })
  }
  fireEvent.keyDown(input, { key: 'Enter' })
  expect(followUp).not.toHaveBeenCalled()
  expect(submit).not.toHaveBeenCalled()

  fireEvent.keyDown(input, shortcut)
  fireEvent.click(screen.getByRole('button', { name: 'Add to current run' }))
  fireEvent.click(screen.getByRole('button', { name: 'Start run' }))
  expect(followUp).toHaveBeenCalledTimes(2)
  expect(submit).toHaveBeenCalledTimes(1)

  rerender(<Composer {...props} canSubmit={false} />)
  fireEvent.keyDown(input, shortcut)
  expect(followUp).toHaveBeenCalledTimes(2)
})

it('reports queued runs and disables duplicate stop requests while stopping', () => {
  const stop = vi.fn()
  const { rerender } = render(<RunControls label="Running" queuedCount={2} onStop={stop} />)
  expect(screen.getByText('2 queued')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Stop run' }))
  expect(stop).toHaveBeenCalledTimes(1)
  rerender(<RunControls label="Stopping" onStop={stop} stopping />)
  expect(screen.queryByText('2 queued')).toBeNull()
  expect(screen.getByRole<HTMLButtonElement>('button', { name: 'Stop run' }).disabled).toBe(true)
})

it('mounts activity details only when expanded and shows a collapsed failure summary', () => {
  const tool = (open: boolean) => (
    <ToolActivity
      title="Shell"
      state="Failed"
      failed
      running={false}
      failure="Command failed"
      start="2026-01-01T00:00:00Z"
      end="2026-01-01T00:01:05Z"
      repository="example/repo"
      open={open}
    >
      <p>Full tool output</p>
    </ToolActivity>
  )
  const group = (open: boolean, toolOpen = false) => (
    <ActivityGroup label="Activity" open={open}>
      {tool(toolOpen)}
    </ActivityGroup>
  )
  const { rerender } = render(group(false))
  expect(screen.queryByText('Shell')).toBeNull()

  rerender(group(true))
  expect(screen.getByText('Failed')).toBeTruthy()
  expect(screen.getByText('1m 5s')).toBeTruthy()
  expect(screen.getByRole('status').textContent).toBe('Command failed')
  expect(screen.queryByText('Full tool output')).toBeNull()

  rerender(group(true, true))
  expect(screen.getByText('Full tool output')).toBeTruthy()
  expect(screen.getByText('example/repo')).toBeTruthy()
  expect(screen.queryByText('Command failed')).toBeNull()
  rerender(group(false))
  expect(screen.queryByText('Full tool output')).toBeNull()
})

it('reveals the latest streaming text without extending its deadline on each update', () => {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false)
  vi.useFakeTimers({ toFake: ['performance', 'requestAnimationFrame', 'cancelAnimationFrame'] })
  const initial = 'Start'
  const first = initial + ' '.repeat(20) + 'first'
  const latest = first + ' second'
  const { container, rerender } = render(
    <StreamingMessage kind="text" text={initial} animate={false} />,
  )
  rerender(<StreamingMessage kind="text" text={first} />)
  act(() => vi.advanceTimersByTime(100))
  expect(container.textContent).not.toBe(first)
  rerender(<StreamingMessage kind="text" text={latest} />)
  act(() => vi.advanceTimersByTime(116))
  expect(container.textContent).toBe(latest)

  rerender(<StreamingMessage kind="text" text="Replacement" />)
  expect(container.textContent).toBe('Replacement')
  rerender(<StreamingMessage kind="text" text="Replacement appended" />)
  fireEvent(document, new Event('visibilitychange'))
  expect(container.textContent).toBe('Replacement appended')
})

it('requests a deferred message and reflects its loading and completion states', () => {
  const load = vi.fn()
  const props = { id: 'message', text: 'Full message' }
  const { rerender } = render(<AssistantMessage {...props} deferredId={1} load={load} />)
  expect(screen.queryByText('Full message')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Load message' }))
  expect(load).toHaveBeenCalledTimes(1)
  rerender(<AssistantMessage {...props} deferredId={1} load={load} loading />)
  expect(screen.getByRole('button', { name: /Loading message/ }).getAttribute('aria-busy')).toBe(
    'true',
  )
  rerender(<AssistantMessage {...props} />)
  expect(screen.getByText('Full message')).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Loading message/ })).toBeNull()
})

it('presents review content, caller-owned actions and errors in the approval dialog', async () => {
  const approve = vi.fn()
  const reject = vi.fn()
  const close = vi.fn()
  render(
    <>
      <ApprovalList label="Approvals">
        <ApprovalCard title="Publish changes" description="Proposed publication">
          <Button>Review</Button>
        </ApprovalCard>
      </ApprovalList>
      <Dialog open onOpenChange={close}>
        <ReviewDialog
          title="Review publication"
          actions={
            <>
              <Button onClick={approve}>Approve</Button>
              <Button onClick={reject}>Reject</Button>
            </>
          }
          error={<p>Publication failed</p>}
        >
          <p>Proposed patch</p>
        </ReviewDialog>
      </Dialog>
    </>,
  )
  const dialog = within(await screen.findByRole('dialog', { name: 'Review publication' }))
  expect(dialog.getByText('Proposed patch')).toBeTruthy()
  expect(dialog.getByText('Publication failed')).toBeTruthy()
  fireEvent.click(dialog.getByRole('button', { name: 'Approve' }))
  fireEvent.click(dialog.getByRole('button', { name: 'Reject' }))
  expect(approve).toHaveBeenCalledTimes(1)
  expect(reject).toHaveBeenCalledTimes(1)
  fireEvent.click(dialog.getByRole('button', { name: 'Close' }))
  expect(close.mock.calls[0]?.[0]).toBe(false)
})

it('keeps inference grouping independent of the enclosing activity disclosure', () => {
  const inspect = vi.fn()
  const view = (open: boolean) => (
    <ActivityGroup label="Activity" open={open}>
      <InferenceGroup onInspect={inspect}>Reasoning</InferenceGroup>
      <InferenceGroup>Tool call</InferenceGroup>
    </ActivityGroup>
  )
  const { container, rerender } = render(view(false))
  expect(screen.queryByText('Reasoning')).toBeNull()
  rerender(view(true))
  expect(screen.getByText('Reasoning')).toBeTruthy()
  expect(screen.getByText('Tool call')).toBeTruthy()
  expect(container.querySelectorAll('[data-slot="inference-group"]')).toHaveLength(2)
  expect(container.querySelector('details[data-slot="inference-group"]')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Inspect inference' }))
  expect(inspect).toHaveBeenCalledTimes(1)
  rerender(view(false))
  expect(screen.queryByText('Reasoning')).toBeNull()
})
