import { describe, expect, it } from 'vitest'
import type { Activity } from '@/domain/run'
import { appendActivity, latestDiffs, activityByRun } from '@/application/session/activity'

function activity(id: number, text: string, repository = 'example/xi'): Activity {
  return { id, text, kind: 'diff', runId: 'run', detail: null, repository }
}

describe('session activity', () => {
  it('merges reconnects without duplicating or reordering activity', () => {
    const events = [activity(2, 'second')]
    expect(appendActivity(events, events[0])).toBe(events)
    expect(appendActivity(events, activity(1, 'first')).map((event) => event.id)).toEqual([1, 2])
  })

  it('keeps the latest diff for each repository, including an empty diff', () => {
    const events = [activity(1, '+ old'), activity(2, '+ tools', 'example/tools'), activity(3, '')]
    expect(latestDiffs(events).get('example/xi')?.text).toBe('')
    expect(latestDiffs(events).get('example/tools')?.text).toBe('+ tools')
  })
})

it('pairs interleaved tool results by invocation, preserving older entries and narrative order', () => {
  const event = (id: number, kind: string, toolCallId?: string): Activity =>
    ({ ...activity(id, 'shell'), kind, toolCallId })
  const entries = activityByRun([
    event(1, 'tool_call', 'a'), event(2, 'text'), event(3, 'tool_call', 'b'),
    event(4, 'tool_result', 'b'), event(5, 'tool_error', 'a'), event(6, 'tool_result'),
    event(7, 'tool_result', 'missing'),
  ]).get('run')!
  expect(entries.map(entry => [entry.id, entry.result?.id])).toEqual([
    [1, 5], [2, undefined], [3, 4], [6, undefined], [7, undefined],
  ])
})
