// @vitest-environment jsdom

import { act, render, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { ApiSchemas, SessionHistoryApi } from '@xi/api-client'
import {
  useLiveHistory,
  useRunSummary,
  useRunUsage,
  useSessionSummary,
  useWorkspaceChanges,
  useToolExecutionInspection,
} from '@/application/history'
import { InspectionSummary } from '@/presentation/sessions/inspection-summary'
import { InferenceInspection } from '@/presentation/sessions/inference-inspection'
import { wireEvent, wireRun, wireRunPage, wireSession } from '../../api-fixtures'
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
      model_profile: 'high',
      summary: runSummary,
      metrics: { tool_calls: toolCalls },
    }),
  )
  const initial = wireRunPage(wireSession, [wireRun('r', 'completed')], [])
  const detail = vi.fn(() => Response.json(initial))
  const api = testApi((url) => {
    if (url.pathname.endsWith('/sessions/s/summary')) return session()
    if (url.pathname.endsWith('/sessions/s/runs/r')) return run()
    if (url.pathname.endsWith('/sessions/s/run-page')) return detail()
    throw new Error('Unexpected request: ' + url)
  })
  let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
  api.history.streamEvents = (_id, _query, callbacks) => {
    handlers = callbacks
    callbacks.onOpen?.()
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  function SessionSummary() {
    const { summary } = useSessionSummary('s')
    return <span>{summary?.content ?? 'No summary'}</span>
  }
  function RunSummary() {
    return <InspectionSummary {...useRunSummary('s', 'r')} />
  }
  function RunUsage() {
    const { metrics } = useRunUsage('s', 'r')
    return <span>{metrics?.toolCalls}</span>
  }
  function Page({ target }: { target: 'closed' | 'session' | 'run' | 'usage' }) {
    useLiveHistory('s')
    if (target === 'session') return <SessionSummary />
    if (target === 'run') return <RunSummary />
    if (target === 'usage') return <RunUsage />
    return null
  }
  const { rerender } = render(<Page target="closed" />, { wrapper: Wrapper })
  await advance()
  expect(session).not.toHaveBeenCalled()
  expect(run).not.toHaveBeenCalled()

  rerender(<Page target="session" />)
  await advance()
  expect(screen.getByText('Session body')).toBeTruthy()
  expect(run).not.toHaveBeenCalled()
  sessionBody = 'Updated session'
  act(() => handlers.onSummaryUpdated?.(null))
  await advance()
  expect(screen.getByText('Updated session')).toBeTruthy()

  rerender(<Page target="run" />)
  await advance()
  expect(screen.getByText('No summary available yet.')).toBeTruthy()
  expect(screen.getByText('Model profile: High')).toBeTruthy()
  runSummary = { title: 'Run title', content: 'Run body' }
  act(() => handlers.onSummaryUpdated?.('other'))
  await advance()
  expect(run).toHaveBeenCalledTimes(1)
  act(() => handlers.onSummaryUpdated?.('r'))
  await advance()
  expect(screen.getByText('Run body')).toBeTruthy()

  rerender(<Page target="usage" />)
  await advance()
  expect(screen.getByText('1')).toBeTruthy()
  toolCalls = 2
  act(() => handlers.onActivity(wireEvent(1, 'usage_updated')))
  await advance()
  expect(screen.getByText('2')).toBeTruthy()

  const reads = run.mock.calls.length
  act(() => handlers.onSummaryUpdated?.(null))
  await advance(6500)
  expect(run).toHaveBeenCalledTimes(reads)
  expect(session).toHaveBeenCalledTimes(2)

  rerender(<Page target="run" />)
  await advance()
  runSummary = { title: 'Run title', content: 'After reconnect' }
  act(() => {
    handlers.onError?.(false)
    handlers.onOpen?.()
  })
  await advance()
  expect(screen.getByText('After reconnect')).toBeTruthy()
  expect(detail).toHaveBeenCalledTimes(2)
})

it('refreshes changes for runs outside the retained conversation page', async () => {
  vi.useFakeTimers()
  const repository = 'example/one'
  const event = {
    ...wireEvent(5, 'run_diff'),
    run_id: 'old',
    repository,
    text: 'updated patch',
  }
  let events: Array<typeof event> = []
  const changes = vi.fn(() => Response.json({ runs: [], events }))
  const initial = wireRunPage(wireSession, [wireRun('r', 'completed')], [])
  const api = testApi((url) => {
    if (url.pathname.endsWith('/run-page')) return Response.json(initial)
    if (url.pathname.endsWith('/changes')) return changes()
    throw new Error('Unexpected request: ' + url)
  })
  let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
  api.history.streamEvents = (_id, _query, callbacks) => {
    handlers = callbacks
    callbacks.onOpen?.()
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  function Changes() {
    const { changes } = useWorkspaceChanges('s')
    return <span>{changes.runs.get('old')?.get(repository)?.text ?? 'No changes'}</span>
  }
  function Page() {
    useLiveHistory('s')
    return <Changes />
  }
  render(<Page />, { wrapper: Wrapper })
  await advance()
  expect(screen.getByText('No changes')).toBeTruthy()
  events = [event]
  act(() => handlers.onActivity(event))
  await advance()
  expect(screen.getByText('updated patch')).toBeTruthy()
})

it('reads and refreshes a tool inspection independently of retained run history', async () => {
  vi.useFakeTimers()
  let execution: ApiSchemas['ToolExecutionResponse'] = {
    id: 'execution',
    run_id: 'old',
    call_id: 'call',
    name: 'shell',
    arguments: '{}',
    state: 'completed',
    result: 'original diagnostic',
    summary: null,
  }
  const summarized = {
    ...wireEvent(3, 'tool_execution_summarized'),
    run_id: 'old',
    text: 'shell',
    tool_call_id: 'call',
    detail: null,
  }
  const read = vi.fn(() => Response.json(execution))
  const initial = wireRunPage(wireSession, [wireRun('r', 'completed')], [])
  const api = testApi((url) => {
    if (url.pathname.endsWith('/run-page')) return Response.json(initial)
    if (url.pathname.endsWith('/tool-executions/execution')) return read()
    throw new Error('Unexpected request: ' + url)
  })
  let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
  api.history.streamEvents = (_id, _query, callbacks) => {
    handlers = callbacks
    callbacks.onOpen?.()
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  function Details() {
    const { inspection } = useToolExecutionInspection('s', {
      runId: 'old',
      callId: 'call',
      executionId: 'execution',
    })
    return (
      <>
        <span>{inspection?.result}</span>
        <span>{inspection?.summary?.content ?? 'No summary'}</span>
      </>
    )
  }
  function Page({ open }: { open: boolean }) {
    useLiveHistory('s')
    return open ? <Details /> : null
  }
  const { rerender } = render(<Page open={false} />, { wrapper: Wrapper })
  await advance()
  expect(read).not.toHaveBeenCalled()
  rerender(<Page open />)
  await advance()
  expect(screen.getByText('original diagnostic')).toBeTruthy()
  expect(screen.getByText('No summary')).toBeTruthy()
  act(() => handlers.onActivity({ ...summarized, tool_call_id: 'another' }))
  await advance()
  expect(read).toHaveBeenCalledTimes(1)
  execution = {
    ...execution,
    summary: {
      content: 'finding',
      original_bytes: 100,
      summary_bytes: 20,
      metadata: { exit_code: 0 },
    },
  }
  act(() => handlers.onActivity({ ...summarized, id: 4, detail: null }))
  await advance()
  expect(screen.getByText('finding')).toBeTruthy()
  expect(screen.getByText('original diagnostic')).toBeTruthy()
  expect(read).toHaveBeenCalledTimes(2)
})

it('reads an inference outside the retained page and refreshes it when finished', async () => {
  vi.useFakeTimers()
  const start = {
    ...wireEvent(1, 'inference_started'),
    run_id: 'old',
    activity_id: 1,
    model_request_id: 1,
    observed_at: '2026-01-01T00:00:00Z',
  }
  const finish = {
    ...wireEvent(2, 'inference_finished'),
    run_id: 'old',
    activity_id: 1,
    model_request_id: 1,
    observed_at: '2026-01-01T00:00:02.500Z',
    text: 'completed',
  }
  let events = [start]
  const read = vi.fn(() => Response.json({ events }))
  const initial = wireRunPage(wireSession, [wireRun('r', 'completed')], [])
  const api = testApi((url) => {
    if (url.pathname.endsWith('/run-page')) return Response.json(initial)
    if (url.pathname.endsWith('/activity')) {
      expect(url.searchParams.get('model_request_id')).toBe('1')
      return read()
    }
    if (url.pathname.endsWith('/runs/old')) return Response.json(wireRun('old', 'running'))
    throw new Error('Unexpected request: ' + url)
  })
  let handlers!: Parameters<SessionHistoryApi['streamEvents']>[2]
  api.history.streamEvents = (_id, _query, callbacks) => {
    handlers = callbacks
    callbacks.onOpen?.()
    return () => {}
  }
  const { Wrapper } = queryTest(api)
  function Page({ open }: { open: boolean }) {
    useLiveHistory('s')
    return open ? <InferenceInspection sessionId="s" runId="old" modelRequestId={1} /> : null
  }
  const { rerender } = render(<Page open={false} />, { wrapper: Wrapper })
  await advance()
  expect(read).not.toHaveBeenCalled()
  rerender(<Page open />)
  await advance()
  expect(screen.getByText('Running', { exact: true })).toBeTruthy()
  act(() => handlers.onActivity({ ...finish, id: 9, model_request_id: 7 }))
  await advance()
  expect(read).toHaveBeenCalledTimes(1)
  events = [start, finish]
  act(() => handlers.onActivity(finish))
  await advance()
  expect(screen.getByText('Completed', { exact: true })).toBeTruthy()
  expect(screen.getByText('2.5s')).toBeTruthy()
  expect(read).toHaveBeenCalledTimes(2)
})
