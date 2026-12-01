import { describe, expect, it } from 'vitest'
import {
  type Activity,
  appendActivity,
  reviewChanges,
  activityByRun,
  restoreLoadedToolHistory,
} from '@/domain/history'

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
    expect(reviewChanges(events).workspace.get('example/xi')?.text).toBe('')
    expect(reviewChanges(events).workspace.get('example/tools')?.text).toBe('+ tools')
  })
})

it('pairs interleaved tool results by invocation, preserving older entries and narrative order', () => {
  const event = (id: number, kind: string, toolCallId?: string): Activity => ({
    ...activity(id, 'shell'),
    kind,
    toolCallId,
  })
  const entries = activityByRun([
    event(1, 'tool_call', 'a'),
    event(2, 'text'),
    event(3, 'tool_call', 'b'),
    event(4, 'tool_result', 'b'),
    event(5, 'tool_error', 'a'),
    event(6, 'tool_result'),
    event(7, 'tool_result', 'missing'),
  ]).get('run')!
  expect(entries.map((entry) => [entry.id, entry.result?.id])).toEqual([
    [1, 5],
    [2, undefined],
    [3, 4],
    [6, undefined],
    [7, undefined],
  ])
})

it('resolves shared patches against their own run and preserves independently empty comparisons', () => {
  const events = [
    activity(1, 'first'),
    { ...activity(2, ''), kind: 'run_diff', detail: 'workspace' },
    { ...activity(3, 'cumulative'), runId: 'two' },
    { ...activity(4, ''), runId: 'two', kind: 'run_diff' },
    { ...activity(5, ''), runId: 'missing', kind: 'run_diff', detail: 'workspace' },
  ]
  const { workspace, runs } = reviewChanges(events)
  expect(workspace.get('example/xi')?.text).toBe('cumulative')
  expect(runs.get('run')?.get('example/xi')?.text).toBe('first')
  expect(runs.get('two')?.get('example/xi')?.text).toBe('')
  expect(runs.get('missing')?.get('example/xi')?.kind).toBe('run_diff_unavailable')
})

it.each(['tool_result', 'tool_error', 'tool_cancelled', 'tool_interrupted'])(
  'discards stale previews after %s, including on reconnect',
  (terminalKind) => {
    const event = (id: number, kind: string, runId = 'one'): Activity => ({
      ...activity(id, 'build_project'),
      kind,
      runId,
      toolCallId: 'call',
      detail: String(id),
    })
    const call = event(1, 'tool_call')
    const other = event(2, 'tool_progress', 'another-run')
    let entries: readonly Activity[] = [call, other, event(3, 'tool_progress')]
    entries = appendActivity(entries, event(5, 'tool_progress'))
    expect(entries.map((item) => item.id)).toEqual([1, 2, 5])
    expect(appendActivity(entries, event(4, 'tool_progress'))).toBe(entries)
    expect(activityByRun(entries).get('one')?.[0].progress?.id).toBe(5)
    entries = appendActivity(entries, event(6, terminalKind))
    expect(entries.map((item) => item.id)).toEqual([1, 2, 6])
    expect(appendActivity(entries, event(4, 'tool_progress'))).toBe(entries)
  },
)

it('retains a complete on-screen tool transcript across the history window boundary', () => {
  const call = { ...activity(2, 'shell'), kind: 'tool_call' }
  const message = { ...activity(3, 'A note'), kind: 'text' }
  const result = { ...activity(4, 'shell'), kind: 'tool_result' }
  const summary = { runId: result.runId, throughEventId: result.id, eventCount: 2 }
  expect(restoreLoadedToolHistory([summary], [call, message, result])).toEqual({
    restored: [call, result],
    remaining: [],
  })
  expect(restoreLoadedToolHistory([summary], [message, result])).toEqual({
    restored: [],
    remaining: [summary],
  })
})
