import { expect, it } from 'vitest'
import { reconcileLatestRunPage } from '@/application/session-cache'
import type { RunPage } from '@/application/read-models'
import { activity, run, session } from '../../../session-fixtures'

const earlier = run('earlier', 'completed')
const queued = run('r', 'queued')
const initial: RunPage = {
  session,
  runs: [earlier, queued],
  events: [activity(1, 'queued')],
  runPageInfo: { firstRunNumber: 1, totalRuns: 2, queuedCount: 1 },
  liveResumeCursor: 1,
  coveredRunIds: [earlier.id, queued.id],
  toolHistorySummaries: [],
}

it('keeps the newer conversation snapshot when an older read finishes last', () => {
  const cancelled = run('r', 'cancelled')
  const current = reconcileLatestRunPage({
    ...initial,
    runs: [earlier, cancelled],
    events: [...initial.events, activity(2, 'cancelled')],
    runPageInfo: { ...initial.runPageInfo, queuedCount: 0 },
    liveResumeCursor: 2,
  })
  expect(reconcileLatestRunPage(initial, current)).toBe(current)
})

it('retains hydrated messages on conversation refresh', () => {
  const answer = { ...activity(3, 'completed'), runId: earlier.id, text: 'Archived answer' }
  const current = reconcileLatestRunPage({
    ...initial,
    events: [answer],
    liveResumeCursor: 3,
  })
  const refreshed = reconcileLatestRunPage(
    {
      ...initial,
      events: [{ ...answer, text: '', textDeferred: true }],
      liveResumeCursor: 3,
    },
    current,
  )
  expect(refreshed.events).toEqual([answer])
})

it('starts live synchronization at the snapshot marker rather than the last returned event', () => {
  const loaded = reconcileLatestRunPage({ ...initial, liveResumeCursor: 17 })
  expect(loaded.events.at(-1)?.id).toBe(1)
  expect(loaded.liveResumeCursor).toBe(17)
})
