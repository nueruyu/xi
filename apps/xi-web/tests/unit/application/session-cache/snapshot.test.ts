import { expect, it } from 'vitest'
import { mergeRunPage, reconcileSnapshot } from '@/application/session-cache'
import { activity, run, session } from '../../../session-fixtures'

const earlier = run('earlier', 'completed')
const queued = run('r', 'queued')
const initial = { session, runs: [earlier, queued], events: [activity(1, 'queued')] }
const cancelled = run('r', 'cancelled')

it('keeps a cancellation and earlier runs when an older full snapshot arrives last', () => {
  const observed = {
    ...reconcileSnapshot(initial),
    events: [...initial.events, activity(2, 'cancelled')],
  }
  const current = mergeRunPage(observed, { partial: true, cursor: 2, runs: [cancelled] })
  const result = reconcileSnapshot(initial, current)
  expect(result.runs).toEqual([earlier, cancelled])
  expect(result.events).toEqual(observed.events)
  expect(result.runsCursor).toBe(2)
})

it('updates changed runs in place and appends new runs in server order', () => {
  const next = run('next', 'queued')
  const cache = reconcileSnapshot(initial)
  expect(mergeRunPage(cache, { partial: true, cursor: 2, runs: [next, cancelled] })?.runs).toEqual([
    earlier,
    cancelled,
    next,
  ])
  expect(mergeRunPage(cache, { partial: false, cursor: 2, runs: [next] })?.runs).toEqual([next])
  expect(mergeRunPage(cache, { partial: false, cursor: 0, runs: [] })).toBe(cache)
  expect(mergeRunPage(undefined, { partial: false, cursor: 2, runs: [next] })).toBeUndefined()
})
