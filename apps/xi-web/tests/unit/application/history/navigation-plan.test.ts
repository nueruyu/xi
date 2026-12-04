import { expect, it } from 'vitest'
import {
  earlierNavigation,
  laterNavigation,
  matchNavigation,
  navigationBounds,
} from '@/application/history/navigation-plan'
import { activity, run } from '../../../session-fixtures'

const latest = { pinnedStartRunId: null, endBeforeRunId: null }

it('plans page reads relative to the loaded window', () => {
  const runs = [run('r3', 'completed'), run('r4', 'completed')]
  const page = { firstRunNumber: 3, totalRuns: 5, queuedCount: 0 }
  const bounds = navigationBounds(runs, latest, page)
  expect(bounds).toEqual({ start: 0, end: 2, earlier: 2, later: 1 })
  expect(earlierNavigation(runs, bounds, true, true)).toEqual({
    page: { direction: 'before', anchor: 'r3' },
    focusAddedRun: true,
  })
  expect(laterNavigation(runs, bounds, true)).toEqual({
    page: { direction: 'after', anchor: 'r4' },
  })
})

it('plans a read around an unloaded match, but focuses a loaded match directly', () => {
  const first = run('first', 'completed')
  const last = run('last', 'completed')
  const focus = { target: { kind: 'event' as const, runId: 'first', eventId: 1 }, query: 'test' }
  const event = { ...activity(1, 'text'), runId: 'first' }
  const archive = { runs: [first, last], events: [event, activity(2, 'text')] }
  const matchText = { runs: [first], events: [event] }
  expect(matchNavigation([last], true, focus, archive)).toEqual({
    kind: 'navigate',
    request: { page: { direction: 'at', anchor: 'first' }, focus, matchText },
  })
  expect(matchNavigation([first], true, focus, archive)).toEqual({
    kind: 'focus',
    focus,
    matchText,
  })
})

it('selects only the preceding run range for an unpaged history', () => {
  const runs = Array.from({ length: 55 }, (_, i) => run(String(i), 'completed'))
  const bounds = navigationBounds(runs, latest)
  expect(earlierNavigation(runs, bounds, false, true)).toEqual({
    destination: { kind: 'earlier', startRunId: '0', focusRunId: '4' },
    requiredRunIds: ['0', '1', '2', '3', '4'],
  })
  expect(laterNavigation(runs, bounds, false)).toBeUndefined()
})
