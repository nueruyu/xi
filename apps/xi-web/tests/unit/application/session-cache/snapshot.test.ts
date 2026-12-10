import { expect, it } from 'vitest'
import { reconcileInitialSnapshot } from '@/application/session-cache'
import type { InitialConversationSnapshot } from '@/application/read-models'
import { activity, run, session } from '../../../session-fixtures'

const earlier = run('earlier', 'completed')
const queued = run('r', 'queued')
const initial: InitialConversationSnapshot = {
  session,
  runs: [earlier, queued],
  events: [activity(1, 'queued')],
  conversationPage: { firstRunNumber: 1, totalRuns: 2, queuedCount: 1 },
  liveResumeCursor: 1,
  coveredRunIds: [earlier.id, queued.id],
  toolHistorySummaries: [],
}

it('keeps the newer conversation snapshot when an older read finishes last', () => {
  const cancelled = run('r', 'cancelled')
  const current = reconcileInitialSnapshot({
    ...initial,
    runs: [earlier, cancelled],
    events: [...initial.events, activity(2, 'cancelled')],
    conversationPage: { ...initial.conversationPage, queuedCount: 0 },
    liveResumeCursor: 2,
  })
  expect(reconcileInitialSnapshot(initial, current)).toBe(current)
})

it('retains hydrated messages on conversation refresh', () => {
  const answer = { ...activity(3, 'completed'), runId: earlier.id, text: 'Archived answer' }
  const current = reconcileInitialSnapshot({
    ...initial,
    events: [answer],
    liveResumeCursor: 3,
  })
  const refreshed = reconcileInitialSnapshot(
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
  const loaded = reconcileInitialSnapshot({ ...initial, liveResumeCursor: 17 })
  expect(loaded.events.at(-1)?.id).toBe(1)
  expect(loaded.liveResumeCursor).toBe(17)
})
