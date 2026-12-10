import { QueryClient } from '@tanstack/react-query'
import { expect, it } from 'vitest'
import { queryKeys, releaseHistoryDetails } from '@/application/queries'
import {
  mergeConversationPage,
  receiveLiveHistory,
  reconcileInitialSnapshot,
} from '@/application/session-cache'
import type { InitialConversationSnapshot } from '@/application/read-models'
import { activity, run, session } from '../../../session-fixtures'

function page(first: number, count: number, total = 120, size = 0): InitialConversationSnapshot {
  const runs = Array.from({ length: count }, (_, index) => run(String(first + index), 'completed'))
  return {
    session,
    runs,
    events: runs.map(({ id }) => ({
      ...activity(Number(id), 'completed'),
      runId: id,
      text: 'a'.repeat(size),
    })),
    toolHistorySummaries: [],
    coveredRunIds: runs.map(({ id }) => id),
    liveResumeCursor: total,
    conversationPage: { firstRunNumber: first, totalRuns: total, queuedCount: 0 },
  }
}

it('evicts the distant range by bytes and reloads it without moving the live cursor', () => {
  const initial = reconcileInitialSnapshot(page(81, 40, 120, 32_768))
  const back = mergeConversationPage(initial, page(41, 40, 120, 32_768), {
    direction: 'before',
    anchor: '81',
  })
  expect(back.conversationPage?.firstRunNumber).toBe(41)
  expect(back.runs.some(({ id }) => id === '81')).toBe(true)
  expect(back.runs.some(({ id }) => id === '120')).toBe(false)
  expect(back.events).toHaveLength(back.runs.length)
  expect(back.runIdsWithLoadedHistory).toHaveLength(back.runs.length)

  const anchor = Number(back.runs.at(-1)?.id)
  const forward = mergeConversationPage(back, page(anchor + 1, 120 - anchor, 120, 32_768), {
    direction: 'after',
    anchor: String(anchor),
  })
  expect(forward.runs.at(-1)?.id).toBe('120')
  expect(forward.runs[0]?.id).not.toBe('41')
  expect(forward.liveResumeCursor).toBe(initial.liveResumeCursor)
})

it('keeps the current page when the live tail changes while reading older runs', () => {
  const latest = reconcileInitialSnapshot(page(81, 40))
  const older = mergeConversationPage(latest, page(21, 20), { direction: 'at', anchor: '21' })
  const updated = reconcileInitialSnapshot(page(82, 40, 121), older)
  expect(updated.runs).toEqual(older.runs)
  expect(updated.conversationPage?.totalRuns).toBe(121)

  const live = receiveLiveHistory(updated, {
    events: [{ ...activity(200, 'text'), runId: '1' }],
    receivedThrough: 200,
  })
  expect(live.events).toEqual(updated.events)
  expect(live.liveResumeCursor).toBe(200)
})

it('does not leave a gap when refreshing the tail after many new runs', () => {
  const initial = reconcileInitialSnapshot(page(81, 40))
  const fresh = reconcileInitialSnapshot(page(170, 31, 200), initial)
  expect(fresh.conversationPage?.firstRunNumber).toBe(170)
  expect(fresh.runs[0]?.id).toBe('170')
  expect(fresh.events).toHaveLength(31)
})

it('releases fetched detail for an evicted run without clearing the retained run', () => {
  const latest = reconcileInitialSnapshot(page(81, 40))
  const older = mergeConversationPage(latest, page(21, 20), { direction: 'at', anchor: '21' })
  const client = new QueryClient()
  client.setQueryData(queryKeys.event(session.id, 82), latest.events[1])
  client.setQueryData(queryKeys.patch(session.id, 82), 'old patch')
  client.setQueryData(queryKeys.tools(session.id, '82', 82), [latest.events[1]])
  client.setQueryData(queryKeys.event(session.id, 21), older.events[0])

  releaseHistoryDetails(client, session.id, latest, older)

  expect(client.getQueryData(queryKeys.event(session.id, 82))).toBeUndefined()
  expect(client.getQueryData(queryKeys.patch(session.id, 82))).toBeUndefined()
  expect(client.getQueryData(queryKeys.tools(session.id, '82', 82))).toBeUndefined()
  expect(client.getQueryData(queryKeys.event(session.id, 21))).toEqual(older.events[0])
})

it('does not let an older latest-page navigation overwrite a newer Run snapshot', () => {
  const stale = page(81, 40)
  stale.runs = [...stale.runs.slice(0, -1), run('120', 'running')]
  stale.conversationPage = {
    ...stale.conversationPage,
    current: { id: '120', status: 'running' },
  }
  const current = reconcileInitialSnapshot({
    ...page(81, 40, 121),
    liveResumeCursor: 122,
  })
  expect(mergeConversationPage(current, stale, { direction: 'latest' })).toBe(current)
})
