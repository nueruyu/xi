// @vitest-environment jsdom

import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ReactNode } from 'react'
import type { XiApi } from '@xi/api-client'
import {
  InstructionComposerStoreProvider,
  useInstructionComposer,
  useInstructionReuse,
} from '@/application/run'
import { instructionLimit } from '@/domain/run'
import { createBrowserInstructionComposerStore } from '@/infrastructure/instructions'
import { queryTest, testApi } from '../../../query-test'
import { wireRun } from '../../../api-fixtures'

function composerTest(api: XiApi) {
  const { client, Wrapper } = queryTest(api)
  const store = createBrowserInstructionComposerStore()
  function Providers({ children }: { children: ReactNode }) {
    return (
      <Wrapper>
        <InstructionComposerStoreProvider value={store}>
          {children}
        </InstructionComposerStoreProvider>
      </Wrapper>
    )
  }
  const onSent = vi.fn()
  const useComposer = (id?: string) =>
    useInstructionComposer('s', id ? { id } : undefined, false, false, onSent)
  return { client, store, Providers, useComposer }
}

it('retries a follow-up after reloading even when a different run is active', async () => {
  const sent: { path: string; body: unknown }[] = []
  const api = testApi((url, init) => {
    if (init?.method === 'POST') {
      sent.push({ path: url.pathname, body: JSON.parse(String(init.body)) })
      return new Response(null, { status: sent.length === 1 ? 504 : 202 })
    }
    throw new Error('Unexpected request: ' + url)
  })
  const first = composerTest(api)
  const original = renderHook(() => first.useComposer('a'), { wrapper: first.Providers })
  act(() => original.result.current.setModelProfile('high'))
  act(() => original.result.current.setText('Keep the original destination'))
  act(() => original.result.current.submit(true))
  await waitFor(() => expect(original.result.current.retrying).toBe(true))
  expect(original.result.current.error).toContain('Delivery could not be confirmed')
  original.unmount()
  first.client.clear()

  const second = composerTest(api)
  const reloaded = renderHook(() => second.useComposer('b'), { wrapper: second.Providers })
  expect(reloaded.result.current.text).toBe('Keep the original destination')
  expect(reloaded.result.current.retryIsFollowUp).toBe(true)
  expect(reloaded.result.current.canAddToCurrent).toBe(false)
  act(() => reloaded.result.current.submit(false))
  await waitFor(() => expect(reloaded.result.current.text).toBe(''))
  expect(sent).toHaveLength(2)
  expect(sent[1]).toEqual(sent[0])
  expect(sent[0]).toEqual({
    path: '/api/sessions/s/runs/a/follow-ups',
    body: { prompt: 'Keep the original destination', submission_id: expect.any(String) },
  })
})

it('restores the selection independently of the draft and retains it after clearing', () => {
  const api = testApi(() => {
    throw new Error('Unexpected request')
  })
  const first = composerTest(api)
  const original = renderHook(() => first.useComposer(), { wrapper: first.Providers })
  act(() => original.result.current.setModelProfile('low'))
  act(() => original.result.current.setText('Unsent instruction'))
  original.unmount()

  const second = composerTest(api)
  const restored = renderHook(() => second.useComposer(), { wrapper: second.Providers })
  expect(restored.result.current.modelProfile).toBe('low')
  expect(restored.result.current.text).toBe('Unsent instruction')
  act(() => restored.result.current.setText(''))
  expect(restored.result.current.modelProfile).toBe('low')
  expect(second.store.getSessionStore('s').getState().draft).toBeNull()
  restored.unmount()

  const third = composerTest(api)
  const empty = third.store.getSessionStore('s').getState()
  expect(empty).toEqual({ modelProfile: 'low', draft: null })
})

it('restores a previously stored draft without changing its delivery identity', () => {
  const draft = { text: 'Retry this', submissionId: 'original', attemptedRun: null }
  window.sessionStorage.setItem(
    'xi.session-draft.s',
    JSON.stringify({ ...draft, modelProfile: 'high' }),
  )
  const composer = createBrowserInstructionComposerStore()
  const state = composer.getSessionStore('s').getState()
  expect(state).toEqual({ modelProfile: 'high', draft })
  expect(composer.recordDeliveryAttempt('s', 'original', 'another')).toEqual({
    draft,
    runId: null,
    modelProfile: 'high',
  })
})

it('keeps the selected profile on an unconfirmed new-run retry after reload', async () => {
  const sent: unknown[] = []
  const api = testApi((url, init) => {
    if (init?.method !== 'POST' || !url.pathname.endsWith('/messages')) {
      throw new Error('Unexpected request: ' + url)
    }
    sent.push(JSON.parse(String(init.body)))
    return sent.length === 1
      ? new Response(null, { status: 504 })
      : Response.json({ run: wireRun('received', 'queued') }, { status: 202 })
  })
  const first = composerTest(api)
  const original = renderHook(() => first.useComposer(), { wrapper: first.Providers })
  expect(original.result.current.modelProfile).toBe('medium')
  act(() => original.result.current.setModelProfile('high'))
  act(() => original.result.current.setText('Start a new run'))
  act(() => original.result.current.submit(false))
  await waitFor(() =>
    expect(original.result.current.error).toContain('Delivery could not be confirmed'),
  )
  original.unmount()
  first.client.clear()

  const second = composerTest(api)
  const reloaded = renderHook(() => second.useComposer('other'), { wrapper: second.Providers })
  expect(reloaded.result.current.modelProfile).toBe('high')
  act(() => reloaded.result.current.setModelProfile('low'))
  act(() => reloaded.result.current.submit(false))
  await waitFor(() => expect(reloaded.result.current.text).toBe(''))
  expect(reloaded.result.current.modelProfile).toBe('high')
  expect(sent).toEqual([
    { prompt: 'Start a new run', submission_id: expect.any(String), model_profile: 'high' },
    sent[0],
  ])
})

it('keeps a rejected follow-up editable for a new queued instruction', async () => {
  const sent: string[] = []
  const api = testApi((url, init) => {
    if (init?.method === 'POST') sent.push(url.pathname)
    if (url.pathname.endsWith('/follow-ups')) {
      return Response.json({ detail: 'The run has already finished.' }, { status: 409 })
    }
    if (url.pathname.endsWith('/messages')) {
      return Response.json({ run: wireRun('b', 'queued') }, { status: 202 })
    }
    throw new Error('Unexpected request: ' + url)
  })
  const { Providers, useComposer } = composerTest(api)
  const { result, rerender } = renderHook(({ id }: { id?: string }) => useComposer(id), {
    wrapper: Providers,
    initialProps: { id: 'a' as string | undefined },
  })
  act(() => result.current.setText('Keep this useful instruction'))
  act(() => result.current.submit(true))
  await waitFor(() => expect(result.current.error).toBe('The run has already finished.'))
  expect(result.current.text).toBe('Keep this useful instruction')
  expect(result.current.retrying).toBe(false)
  rerender({ id: undefined })
  act(() => result.current.submit(false))
  await waitFor(() => expect(result.current.text).toBe(''))
  expect(sent).toEqual(['/api/sessions/s/runs/a/follow-ups', '/api/sessions/s/messages'])
})

it('reuses undelivered instructions without sending and restores the draft on reload', () => {
  const request = vi.fn(() => {
    throw new Error('Unexpected request')
  })
  const api = testApi(request)
  const first = composerTest(api)
  const { result, unmount } = renderHook(
    () => ({ composer: first.useComposer(), reuse: useInstructionReuse('s', false) }),
    { wrapper: first.Providers },
  )
  const prompt = 'Preserve **both**\nlines.'
  act(() => result.current.reuse.reuse(prompt))
  expect(result.current.composer.text).toBe(prompt)
  act(() => result.current.composer.setText('Existing draft'))
  act(() => result.current.reuse.reuse(prompt))
  expect(result.current.composer.text).toBe('Existing draft\n\n' + prompt)
  unmount()

  const second = composerTest(api)
  const reloaded = renderHook(() => second.useComposer(), { wrapper: second.Providers })
  expect(reloaded.result.current.text).toBe('Existing draft\n\n' + prompt)
  expect(request).not.toHaveBeenCalled()
})

it.each(['accepted', 'rejected'] as const)(
  'reconciles %s delivery across composer unmount and reload',
  async (outcome) => {
    let acknowledge!: (response: Response) => void
    const pending = new Promise<Response>((resolve) => {
      acknowledge = resolve
    })
    const request = vi.fn((url: URL) => {
      if (url.pathname.endsWith('/messages')) return pending
      throw new Error('Unexpected request: ' + url)
    })
    const api = testApi(request)
    const first = composerTest(api)
    const prompt = 'Keep this instruction until the server answers.'
    const original = renderHook(() => first.useComposer(), { wrapper: first.Providers })
    act(() => original.result.current.setText(prompt))
    act(() => original.result.current.submit(false))
    await waitFor(() => expect(request).toHaveBeenCalledTimes(1))
    original.unmount()
    const reopened = renderHook(() => first.useComposer(), { wrapper: first.Providers })
    expect(reopened.result.current.text).toBe(prompt)
    expect(reopened.result.current.sending).toBe(true)
    expect(reopened.result.current.retrying).toBe(false)
    acknowledge(
      outcome === 'accepted'
        ? Response.json({ run: wireRun('received', 'completed') }, { status: 202 })
        : Response.json({ detail: 'Instruction rejected' }, { status: 409 }),
    )
    await waitFor(() => expect(reopened.result.current.sending).toBe(false))
    const expected = outcome === 'accepted' ? '' : prompt
    expect(reopened.result.current.text).toBe(expected)
    if (outcome === 'rejected') {
      expect(reopened.result.current.error).toBe('Instruction rejected')
    }
    reopened.unmount()
    first.client.clear()

    const second = composerTest(api)
    const reloaded = renderHook(() => second.useComposer(), { wrapper: second.Providers })
    expect(reloaded.result.current.text).toBe(expected)
    expect(reloaded.result.current.retrying).toBe(false)
  },
)

it('accepts the full code-point limit and refuses to send text beyond it', () => {
  const request = vi.fn(() => {
    throw new Error('Unexpected request')
  })
  const { Providers, useComposer } = composerTest(testApi(request))
  const { result } = renderHook(() => useComposer(), { wrapper: Providers })
  const prompt = '\u{20bb7}'.repeat(instructionLimit)
  act(() => result.current.setText(prompt))
  expect(result.current.canSend).toBe(true)
  expect(result.current.overLimit).toBe(false)
  act(() => result.current.setText(prompt + 'a'))
  expect(result.current.canSend).toBe(false)
  expect(result.current.overLimit).toBe(true)
  act(() => result.current.submit(false))
  expect(result.current.text).toBe(prompt + 'a')
  expect(request).not.toHaveBeenCalled()
})
