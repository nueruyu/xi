import { expect, it } from 'vitest'
import { inferenceActivity, type HistoryRecord } from '@/domain/history'

const start: HistoryRecord = {
  id: 1,
  runId: 'r',
  kind: 'inference_started',
  text: 'started',
  observedAt: '2026-01-01T12:00:00Z',
  detail: null,
  repository: null,
}

it('derives the request state independently of reasoning output', () => {
  expect(inferenceActivity([], 'running')).toBeNull()
  expect(inferenceActivity([start], 'running')).toMatchObject({
    state: 'running',
    finishedAt: null,
    durationMs: null,
  })
  expect(inferenceActivity([start], 'interrupted')?.state).toBe('interrupted')
})

it.each(['completed', 'failed', 'cancelled'])('preserves the %s outcome and timing', (state) => {
  const finish: HistoryRecord = {
    ...start,
    id: 2,
    kind: 'inference_finished',
    text: state,
    observedAt: '2026-01-01T12:00:02.500Z',
  }
  expect(inferenceActivity([start, finish], 'running')).toMatchObject({
    state,
    durationMs: 2500,
  })
})
