// @vitest-environment jsdom

import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { SessionHistoryApi } from '@xi/api-client'
import { useLiveHistory } from '@/application/history'
import { usePublicationApprovalQueries, useSessions } from '@/application/queries'
import { queryTest, testApi } from '../../../query-test'
import { wireRunPage, wireEvent, wireRun, wireSession } from '../../../api-fixtures'

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
  // Query observers and React effects schedule their own notifications.
  await act(async () => {
    await vi.advanceTimersByTimeAsync(25)
  })
}

it('polls the session title and revoked grants without reloading conversation history', async () => {
  vi.useFakeTimers()
  let title = wireSession.title
  let grant = true
  const detail = vi.fn(() => Response.json(wireRunPage(wireSession, [], [])))
  const api = testApi((url) => {
    if (url.pathname.endsWith('/publication-approvals')) {
      return Response.json({
        pending: [],
        grants: grant ? [{ action: 'push', repository: 'example/one', branch: 'xi/work' }] : [],
      })
    }
    if (url.pathname === '/api/sessions/s/run-page') return detail()
    if (url.pathname === '/api/sessions') {
      return Response.json({ sessions: [{ ...wireSession, title }] })
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn(() => () => {})
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(
    () => {
      useSessions()
      return {
        history: useLiveHistory('s'),
        approvals: usePublicationApprovalQueries('s', false).query,
      }
    },
    { wrapper: Wrapper },
  )
  await advance(100)
  expect(result.current.history.data?.session.title).toBe(wireSession.title)
  expect(result.current.approvals.data?.grants).toHaveLength(1)

  title = 'Renamed in terminal'
  grant = false
  await advance(3100)
  expect(result.current.history.data?.session.title).toBe(title)
  expect(result.current.approvals.data?.grants).toEqual([])
  expect(detail).toHaveBeenCalledTimes(1)
})

it('reconnects a silent stream from its cursor and refreshes recovered runs and usage', async () => {
  vi.useFakeTimers()
  let restarted = false
  const total = {
    requests: 2,
    input_tokens: 100,
    output_tokens: 20,
    cache_read_tokens: 10,
    cache_write_tokens: 0,
    reasoning_tokens: 4,
    cost_usd: '0.00034',
  }
  const usage = { total, by_purpose: { execution: total } }
  const metrics = { tool_calls: 1 }
  const detail = vi.fn(() => {
    const run = restarted
      ? { ...wireRun('r', 'interrupted'), usage, metrics }
      : wireRun('r', 'running')
    const events = [wireEvent(1, 'started')]
    if (restarted) events.push({ ...wireEvent(2, 'interrupted'), text: 'Stopped during restart' })
    return Response.json({
      ...wireRunPage(wireSession, [run], events),
      session_usage: restarted ? { recorded: usage, metrics, missing_runs: 0 } : undefined,
    })
  })
  const api = testApi((url) => {
    if (url.pathname === '/api/sessions/s/run-page') return detail()
    if (url.pathname === '/api/sessions') {
      return Response.json({
        sessions: [{ ...wireSession, last_event_id: restarted ? 2 : 1 }],
      })
    }
    throw new Error('Unexpected request: ' + url)
  })
  const cursors: number[] = []
  const stream: SessionHistoryApi['streamEvents'] = (_id, query, handlers) => {
    cursors.push(query?.cursor ?? 0)
    handlers.onOpen?.()
    if (restarted) {
      handlers.onActivity({ ...wireEvent(2, 'interrupted'), text: 'Stopped during restart' })
    }
    return () => {}
  }
  api.history.streamEvents = stream
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(
    () => {
      useSessions()
      return useLiveHistory('s')
    },
    { wrapper: Wrapper },
  )
  await advance(100)
  expect(result.current.data?.runs[0].status).toBe('running')
  expect(cursors).toEqual([1])
  restarted = true
  await advance(3100)
  await advance(1600)
  expect(cursors.slice(0, 2)).toEqual([1, 1])
  expect(result.current.data?.runs[0].status).toBe('interrupted')
  expect(result.current.data?.events.at(-1)?.text).toBe('Stopped during restart')
  expect(result.current.data?.sessionUsage?.recorded?.total.costUsd).toBe(0.00034)
  expect(detail).toHaveBeenCalledTimes(2)
})

it('catches up from the last cursor when SSE is unavailable and resumes at the new cursor', async () => {
  vi.useFakeTimers()
  let changed = false
  const pages: string[] = []
  const cursors: number[] = []
  const detail = vi.fn(() => {
    const events = [wireEvent(1, 'started')]
    if (changed) events.push({ ...wireEvent(2, 'completed'), text: 'Finished offline' })
    const runs = [wireRun('r', changed ? 'completed' : 'running')]
    return Response.json(wireRunPage(wireSession, runs, events))
  })
  const api = testApi((url) => {
    if (url.pathname === '/api/sessions/s/run-page') return detail()
    if (url.pathname === '/api/sessions') {
      return Response.json({
        sessions: [{ ...wireSession, last_event_id: changed ? 2 : 1 }],
      })
    }
    if (url.pathname.endsWith('/activity')) {
      pages.push(url.searchParams.get('cursor') ?? '')
      return Response.json({ events: [{ ...wireEvent(2, 'completed'), text: 'Finished offline' }] })
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = (_id, query, handlers) => {
    cursors.push(query?.cursor ?? 0)
    handlers.onError?.(true)
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(
    () => {
      useSessions()
      return useLiveHistory('s')
    },
    { wrapper: Wrapper },
  )
  await advance(100)
  expect(result.current.connection).toBe('disconnected')
  await advance(3100)
  expect(cursors.slice(0, 2)).toEqual([1, 1])
  expect(pages).toEqual([])

  changed = true
  await advance(3100)
  await advance(100)
  expect(result.current.data?.runs[0].status).toBe('completed')
  expect(result.current.data?.events.at(-1)?.text).toBe('Finished offline')
  expect(result.current.data?.liveResumeCursor).toBe(2)
  expect(cursors).toContain(2)
  expect(pages).toEqual(['1'])
  expect(detail).toHaveBeenCalledTimes(2)
})

it.each(['reasoning', 'text'] as const)(
  'replaces a %s preview with committed history before displaying the next preview',
  async (kind) => {
    vi.useFakeTimers()
    const api = testApi((url) => {
      if (url.pathname === '/api/sessions/s/run-page')
        return Response.json(
          wireRunPage(wireSession, [wireRun('r', 'running')], [wireEvent(1, 'started')]),
        )
      if (url.pathname === '/api/sessions') return Response.json({ sessions: [wireSession] })
      throw new Error('Unexpected request: ' + url)
    })
    let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
    api.history.streamEvents = (_id, _query, callbacks) => {
      handlers = callbacks
      callbacks.onOpen?.()
      return () => {}
    }
    const { Wrapper } = queryTest(api)
    const { result } = renderHook(() => useLiveHistory('s'), { wrapper: Wrapper })
    await advance(100)
    const output_id = kind === 'text' ? 'output' : undefined
    const preview = { run_id: 'r', kind, text: 'Inspect files', output_id }
    act(() => handlers.onGenerationPreview?.(preview))
    await advance(50)
    expect(result.current.preview?.text).toBe(preview.text)
    act(() =>
      handlers.onActivity({ ...wireEvent(2, kind), text: 'Inspect files first.', output_id }),
    )
    await advance(50)
    expect(result.current.preview).toBeNull()
    expect(result.current.data?.events.at(-1)?.kind).toBe(kind)
    const next = { run_id: 'r', kind: 'tool' as const, text: 'command: ls', tool_name: 'shell' }
    act(() => handlers.onGenerationPreview?.(null))
    act(() => handlers.onGenerationPreview?.(next))
    await advance(50)
    expect(result.current.preview?.text).toBe(next.text)
  },
)
