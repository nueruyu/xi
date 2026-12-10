// @vitest-environment jsdom

import { act, renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { useInspectedRun, useSessionSummary } from '@/application/history'
import { wireRun } from '../../api-fixtures'
import { queryTest, testApi } from '../../query-test'

it('loads only the inspected summary and refreshes it without reloading the session', async () => {
  vi.useFakeTimers()
  const session = vi.fn(() => Response.json({ title: 'Session title', content: 'Session body' }))
  const run = vi
    .fn()
    .mockImplementationOnce(() => Response.json(wireRun('r', 'completed')))
    .mockImplementation(() =>
      Response.json({
        ...wireRun('r', 'completed'),
        summary: { title: 'Run title', content: 'Run body' },
      }),
    )
  const api = testApi((url) => {
    if (url.pathname.endsWith('/sessions/s/summary')) return session()
    if (url.pathname.endsWith('/sessions/s/runs/r')) return run()
    throw new Error('Unexpected request: ' + url)
  })
  const { Wrapper } = queryTest(api)
  const { result, rerender } = renderHook(
    ({ target }: { target: 'closed' | 'session' | 'run' }) => ({
      session: useSessionSummary('s', target === 'session'),
      run: useInspectedRun('s', target === 'run' ? 'r' : null, target === 'run'),
    }),
    { wrapper: Wrapper, initialProps: { target: 'closed' } },
  )
  await act(async () => {
    await vi.advanceTimersByTimeAsync(50)
  })
  expect(session).not.toHaveBeenCalled()
  expect(run).not.toHaveBeenCalled()

  rerender({ target: 'session' })
  await act(async () => {
    await vi.advanceTimersByTimeAsync(50)
  })
  expect(result.current.session.summary?.content).toBe('Session body')
  expect(run).not.toHaveBeenCalled()

  rerender({ target: 'run' })
  await act(async () => {
    await vi.advanceTimersByTimeAsync(50)
  })
  expect(result.current.run.summary).toBeNull()
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3100)
  })
  expect(result.current.run.summary?.content).toBe('Run body')
  expect(session).toHaveBeenCalledTimes(1)
})
