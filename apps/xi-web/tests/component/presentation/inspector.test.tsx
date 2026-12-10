// @vitest-environment jsdom

import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { SessionHistoryApi } from '@xi/api-client'
import { useInspectedRun, useLiveHistory, useSessionSummary } from '@/application/history'
import { wireEvent, wireRun, wireSession } from '../../api-fixtures'
import { queryTest, testApi } from '../../query-test'

async function advance(ms = 50) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
  await act(async () => {
    await vi.advanceTimersByTimeAsync(25)
  })
}

it('refreshes only the inspected data on updates and reconnect, without polling', async () => {
  vi.useFakeTimers()
  let sessionBody = 'Session body'
  let runSummary: { title: string; content: string } | null = null
  let toolCalls = 1
  const session = vi.fn(() => Response.json({ title: 'Session title', content: sessionBody }))
  const run = vi.fn(() =>
    Response.json({
      ...wireRun('r', 'completed'),
      summary: runSummary,
      metrics: { tool_calls: toolCalls },
    }),
  )
  const detail = vi.fn(() =>
    Response.json({ session: wireSession, runs: [wireRun('r', 'completed')], events: [] }),
  )
  const api = testApi((url) => {
    if (url.pathname.endsWith('/sessions/s/summary')) return session()
    if (url.pathname.endsWith('/sessions/s/runs/r')) return run()
    if (url.pathname.endsWith('/sessions/s/runs'))
      return Response.json({ runs: [wireRun('r', 'completed')] })
    if (url.pathname.endsWith('/sessions/s')) return detail()
    throw new Error('Unexpected request: ' + url)
  })
  let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
  api.history.streamEvents = (_id, _query, callbacks) => {
    handlers = callbacks
    callbacks.onOpen?.()
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  const { result, rerender } = renderHook(
    ({ target }: { target: 'closed' | 'session' | 'run' }) => {
      useLiveHistory('s')
      return {
        session: useSessionSummary('s', target === 'session'),
        run: useInspectedRun('s', target === 'run' ? 'r' : null, target === 'run'),
      }
    },
    { wrapper: Wrapper, initialProps: { target: 'closed' } },
  )
  await advance()
  expect(session).not.toHaveBeenCalled()
  expect(run).not.toHaveBeenCalled()

  rerender({ target: 'session' })
  await advance()
  expect(result.current.session.summary?.content).toBe('Session body')
  expect(run).not.toHaveBeenCalled()
  sessionBody = 'Updated session'
  act(() => handlers.onSummaryUpdated?.(null))
  await advance()
  expect(result.current.session.summary?.content).toBe('Updated session')

  rerender({ target: 'run' })
  await advance()
  expect(result.current.run.summary).toBeNull()
  runSummary = { title: 'Run title', content: 'Run body' }
  act(() => handlers.onSummaryUpdated?.('other'))
  await advance()
  expect(run).toHaveBeenCalledTimes(1)
  act(() => handlers.onSummaryUpdated?.('r'))
  await advance()
  expect(result.current.run.summary?.content).toBe('Run body')

  toolCalls = 2
  act(() => handlers.onActivity(wireEvent(1, 'usage_updated')))
  await advance()
  expect(result.current.run.run?.metrics?.toolCalls).toBe(2)

  const reads = run.mock.calls.length
  act(() => handlers.onSummaryUpdated?.(null))
  await advance(6500)
  expect(run).toHaveBeenCalledTimes(reads)
  expect(session).toHaveBeenCalledTimes(2)

  runSummary = { title: 'Run title', content: 'After reconnect' }
  act(() => {
    handlers.onError?.(false)
    handlers.onOpen?.()
  })
  await advance()
  expect(result.current.run.summary?.content).toBe('After reconnect')
  expect(detail).toHaveBeenCalledTimes(1)
})
