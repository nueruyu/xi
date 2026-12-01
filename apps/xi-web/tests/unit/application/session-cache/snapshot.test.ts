import { expect, it } from 'vitest'
import {
  mergeRunPage,
  reconcileInitialSnapshot,
  recordArchivedRunHistory,
  restoreDeferredMessages,
} from '@/application/session-cache'
import { activity, run, session } from '../../../session-fixtures'

const earlier = run('earlier', 'completed')
const queued = run('r', 'queued')
const initial = {
  session,
  runs: [earlier, queued],
  events: [activity(1, 'queued')],
  liveResumeCursor: 1,
  coveredRunIds: [earlier.id, queued.id],
  toolHistorySummaries: [],
}
const cancelled = run('r', 'cancelled')

it('keeps a cancellation and earlier runs when an older full snapshot arrives last', () => {
  const observed = {
    ...reconcileInitialSnapshot(initial),
    events: [...initial.events, activity(2, 'cancelled')],
  }
  const current = mergeRunPage(observed, { partial: true, cursor: 2, runs: [cancelled] })
  const result = reconcileInitialSnapshot(initial, current)
  expect(result.runs).toEqual([earlier, cancelled])
  expect(result.events).toEqual(observed.events)
  expect(result.runUpdateCursor).toBe(2)
})

it('updates changed runs in place and appends new runs in server order', () => {
  const next = run('next', 'queued')
  const cache = reconcileInitialSnapshot(initial)
  expect(mergeRunPage(cache, { partial: true, cursor: 2, runs: [next, cancelled] })?.runs).toEqual([
    earlier,
    cancelled,
    next,
  ])
  expect(mergeRunPage(cache, { partial: false, cursor: 2, runs: [next] })?.runs).toEqual([next])
  expect(mergeRunPage(cache, { partial: false, cursor: 0, runs: [] })).toBe(cache)
  expect(mergeRunPage(undefined, { partial: false, cursor: 2, runs: [next] })).toBeUndefined()
})

it('keeps loaded archive entries when refreshing only recent activity', () => {
  const older = { ...activity(1, 'completed'), runId: earlier.id }
  const recent = activity(2, 'queued')
  const runs = [
    earlier,
    ...Array.from({ length: 50 }, (_, index) => run('recent-' + index, 'completed')),
  ]
  const refreshed = {
    ...initial,
    runs,
    events: [recent],
    liveResumeCursor: 2,
    coveredRunIds: runs.slice(1).map((run) => run.id),
  }
  const cached = recordArchivedRunHistory(reconcileInitialSnapshot(refreshed), {
    runIds: [earlier.id],
    events: [older],
  })
  expect(reconcileInitialSnapshot(refreshed, cached).events).toEqual([older, recent])
})

it('does not treat a newer archive entry as delivered by the live stream', () => {
  const cached = reconcileInitialSnapshot(initial)
  const archived = recordArchivedRunHistory(cached, {
    runIds: [earlier.id],
    events: [activity(10, 'text')],
  })
  expect(archived.liveResumeCursor).toBe(1)
  expect(reconcileInitialSnapshot(initial, archived).liveResumeCursor).toBe(1)
})

it('restores text from the search index when the transcript page has only a placeholder', () => {
  const answer = { ...activity(3, 'completed'), runId: earlier.id, text: 'Archived answer' }
  const placeholder = { ...answer, text: '', textDeferred: true }
  const snapshot = reconcileInitialSnapshot(initial)
  const archived = recordArchivedRunHistory(snapshot, {
    runIds: [earlier.id],
    events: restoreDeferredMessages([placeholder], [answer]),
  })
  expect(archived.events).toEqual([...snapshot.events, answer])
})

it('starts live synchronization at the snapshot marker rather than the last returned event', () => {
  const loaded = reconcileInitialSnapshot({ ...initial, liveResumeCursor: 17 })
  expect(loaded.events.at(-1)?.id).toBe(1)
  expect(loaded.liveResumeCursor).toBe(17)
})
