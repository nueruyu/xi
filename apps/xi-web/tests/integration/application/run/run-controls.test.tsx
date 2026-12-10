// @vitest-environment jsdom

import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import type { SessionEventHandlers } from '@xi/api-client'
import { useLiveHistory } from '@/application/history'
import { usePublicationApprovals } from '@/application/publication'
import { useRunControls } from '@/application/run'
import type { Run } from '@/domain/run'
import { queryTest, testApi } from '../../../query-test'
import { wireConversationPage, wireEvent, wireRun, wireSession } from '../../../api-fixtures'

const noRuns: readonly Run[] = []

it('cancels only the queued run and keeps the active approval until it is decided', async () => {
  let runs = [wireRun('r', 'running'), wireRun('queued', 'queued')]
  const events = [wireEvent(1, 'started')]
  let pending = [{ id: 'approval', run_id: 'r' }]
  let stream: SessionEventHandlers | undefined
  const writes: string[] = []
  const api = testApi((url, init) => {
    if (url.pathname === '/api/sessions/s/conversation') {
      return Response.json(wireConversationPage(wireSession, runs, events))
    }
    if (init?.method === 'POST') {
      writes.push(url.pathname)
      if (url.pathname.endsWith('/runs/queued/cancel')) {
        runs = [runs[0], wireRun('queued', 'cancelled')]
        const event = { ...wireEvent(2, 'cancelled'), run_id: 'queued' }
        events.push(event)
        stream?.onActivity(event)
        return new Response(null, { status: 204 })
      }
      if (url.pathname.endsWith('/publication-approvals/approval')) {
        expect(JSON.parse(String(init.body))).toEqual({ decision: 'deny' })
        pending = []
        runs = [wireRun('r', 'completed'), runs[1]]
        const event = wireEvent(3, 'completed')
        events.push(event)
        stream?.onActivity(event)
        return new Response(null, { status: 204 })
      }
    }
    if (url.pathname.endsWith('/publication-approvals')) {
      return Response.json({ pending, grants: [] })
    }
    throw new Error('Unexpected request: ' + url)
  })
  api.history.streamEvents = vi.fn((_id, _query, handlers) => {
    stream = handlers
    handlers.onOpen?.()
    return () => {}
  })
  const { Wrapper } = queryTest(api)
  const { result } = renderHook(
    () => {
      const history = useLiveHistory('s')
      const controls = useRunControls(
        's',
        history.data?.runs ?? noRuns,
        history.data?.conversationPage,
      )
      const approvals = usePublicationApprovals('s', controls)
      return { history, controls, approvals }
    },
    { wrapper: Wrapper },
  )
  await waitFor(() => expect(result.current.approvals.pending).toHaveLength(1))
  expect(result.current.controls.queuedCount).toBe(1)
  act(() => result.current.controls.cancel('queued'))
  await waitFor(() => expect(result.current.controls.queuedCount).toBe(0))
  expect(result.current.controls.current?.id).toBe('r')
  expect(result.current.approvals.pending).toHaveLength(1)
  expect(result.current.history.data?.runs[1].status).toBe('cancelled')

  act(() => result.current.approvals.decide({ approvalId: 'approval', decision: 'deny' }))
  await waitFor(() => expect(result.current.controls.active).toBe(false))
  expect(result.current.history.data?.runs.map((run) => run.status)).toEqual([
    'completed',
    'cancelled',
  ])
  expect(result.current.approvals.pending).toEqual([])
  expect(writes).toEqual([
    '/api/sessions/s/runs/queued/cancel',
    '/api/sessions/s/publication-approvals/approval',
  ])
})
