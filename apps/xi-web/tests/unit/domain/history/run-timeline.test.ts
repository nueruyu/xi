import { expect, it } from 'vitest'
import { buildRunHistories, buildRunTimeline, type HistoryRecord } from '@/domain/history'
import type { GenerationPreview, Run } from '@/domain/run'

function event(
  id: number,
  kind: string,
  activityId?: number,
  toolCallId?: string,
  detail: string | null = null,
): HistoryRecord {
  return {
    id,
    kind,
    runId: 'r',
    text: 'shell',
    activityId,
    toolCallId,
    detail,
    repository: null,
  }
}

const run: Run = {
  id: 'r',
  prompt: 'Task',
  status: 'running',
  modelProfile: 'medium',
  createdAt: '',
  followUps: [{ id: 'f', prompt: 'Also test it', delivered: false }],
}

const preview: GenerationPreview = {
  runId: 'r',
  text: 'thinking',
  kind: 'reasoning',
  toolName: null,
}

it('uses server group IDs and places the follow-up only at delivery', () => {
  const before = [
    event(1, 'tool_call', 1, 'a'),
    event(2, 'follow_up_accepted', undefined, undefined, 'f'),
    event(3, 'reasoning', 1),
  ]
  const pending = buildRunTimeline(run, buildRunHistories(before).get('r')!, undefined, preview)
  expect(pending.items).toMatchObject([
    { kind: 'activity', id: 1, segments: [{ id: 1, firstEventId: 1 }] },
  ])
  expect(pending.pendingFollowUps).toMatchObject([{ input: { id: 'f' }, eventId: 2 }])
  expect(pending.previewActivityId).toBe(1)

  const records = buildRunHistories([
    ...before,
    event(4, 'follow_up_delivered', undefined, undefined, 'f'),
    event(5, 'tool_error', 1, 'a'),
    event(6, 'tool_call', 2, 'b'),
    event(7, 'text'),
    event(8, 'usage_updated'),
  ]).get('r')!
  // Delivery can arrive before the separate run metadata refresh.
  const timeline = buildRunTimeline(run, records, undefined, preview)
  expect(
    timeline.items.map((item) => {
      if (item.kind === 'activity')
        return item.segments.map((segment) => [
          segment.id,
          segment.firstEventId,
          segment.records.map((record) => record.id),
        ])
      if (item.kind === 'follow-up') return item.deliveryEventId
      return item.kind === 'assistant' ? item.eventId : item.event.id
    }),
  ).toEqual([[[1, 1, [1, 3]]], 4, [[2, 6, [6]]], 7, [[3, undefined, []]]])
  expect(timeline.pendingFollowUps).toEqual([])
  expect(timeline.items[0]).toMatchObject({
    segments: [{ records: [{ id: 1, result: { id: 5 } }, { id: 3 }] }],
  })
  expect(timeline.items[1]).toMatchObject({ kind: 'follow-up', eventId: 2, deliveryEventId: 4 })

  const committed = buildRunTimeline(run, [...records, event(9, 'reasoning', 3)], undefined, null)
  expect(committed.items.at(-1)).toMatchObject({
    id: 3,
    segments: [{ firstEventId: 9, records: [{ id: 9 }] }],
  })
})

it('keeps messages and delivered follow-ups ahead of subsequent activity', () => {
  const records = [
    event(1, 'inference_started', 1),
    event(2, 'text'),
    event(3, 'follow_up_delivered', undefined, undefined, 'f'),
    event(4, 'reasoning', 2),
    event(5, 'inference_finished', 1),
    event(6, 'tool_call', 2, 'a'),
  ]
  const pending = buildRunTimeline(run, records.slice(0, 3), undefined, preview)
  expect(pending.previewActivityId).toBe(2)
  const timeline = buildRunTimeline(run, records, undefined, null)
  expect(timeline.items).toMatchObject([
    { kind: 'activity', id: 1, segments: [{ records: [{ id: 1 }, { id: 5 }] }] },
    { kind: 'assistant', eventId: 2 },
    { kind: 'follow-up', deliveryEventId: 3 },
    { kind: 'activity', id: 2, segments: [{ records: [{ id: 4 }, { id: 6 }] }] },
  ])
})

it('groups consecutive inference segments without crossing a message or delivered follow-up', () => {
  const records = [
    event(1, 'inference_started', 1),
    event(2, 'inference_finished', 1),
    event(3, 'tool_call', 1, 'a'),
    event(4, 'inference_started', 2),
    event(5, 'inference_finished', 2),
    event(6, 'text'),
    event(7, 'inference_started', 3),
    event(8, 'follow_up_delivered', undefined, undefined, 'f'),
    event(9, 'inference_finished', 3),
    event(10, 'reasoning', 4),
  ]
  const timeline = buildRunTimeline(run, records, undefined, null)
  expect(timeline.items).toMatchObject([
    { kind: 'activity', id: 1, segments: [{ id: 1 }, { id: 2 }] },
    { kind: 'assistant', eventId: 6 },
    { kind: 'activity', id: 3, segments: [{ id: 3 }] },
    { kind: 'follow-up', deliveryEventId: 8 },
    { kind: 'activity', id: 4, segments: [{ id: 4 }] },
  ])
})
