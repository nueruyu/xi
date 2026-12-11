import { expect, it } from 'vitest'
import {
  planEarlierNavigation,
  planLaterNavigation,
  planMatchNavigation,
  getNavigationBounds,
} from '@/application/history/navigation-plan'
import { activity, run } from '../../../session-fixtures'

it('plans page reads relative to the loaded window', () => {
  const runs = [run('r3', 'completed'), run('r4', 'completed')]
  const page = { firstRunNumber: 3, totalRuns: 5, queuedCount: 0 }
  const bounds = getNavigationBounds(runs, page)
  expect(bounds).toEqual({ earlier: 2, later: 1 })
  expect(planEarlierNavigation(runs, bounds, true)).toEqual({
    page: { direction: 'before', anchor: 'r3' },
    focusAddedRun: true,
  })
  expect(planLaterNavigation(runs, bounds)).toEqual({
    page: { direction: 'after', anchor: 'r4' },
  })
})

it('plans a read around an unloaded match, but focuses a loaded match directly', () => {
  const first = run('first', 'completed')
  const last = run('last', 'completed')
  const focus = { target: { kind: 'event' as const, runId: 'first', eventId: 1 }, query: 'test' }
  const event = { ...activity(1, 'text'), runId: 'first' }
  const searchableMessages = { runs: [first, last], events: [event, activity(2, 'text')] }
  const matchText = { runs: [first], events: [event] }
  expect(planMatchNavigation([last], focus, searchableMessages)).toEqual({
    kind: 'navigate',
    request: { page: { direction: 'at', anchor: 'first' }, focus, matchText },
  })
  expect(planMatchNavigation([first], focus, searchableMessages)).toEqual({
    kind: 'focus',
    focus,
    matchText,
  })
})
