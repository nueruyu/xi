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
  expect(pending.items).toMatchObject([{ kind: 'activity', id: 1, firstEventId: 1 }])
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
        return [item.id, item.firstEventId, item.records.map((record) => record.id)]
      if (item.kind === 'follow-up') return item.deliveryEventId
      return item.kind === 'assistant' ? item.eventId : item.event.id
    }),
  ).toEqual([[1, 1, [1, 3]], 4, [2, 6, [6]], 7, [3, undefined, []]])
  expect(timeline.pendingFollowUps).toEqual([])
  expect(timeline.items[0]).toMatchObject({ records: [{ id: 1, result: { id: 5 } }, { id: 3 }] })
  expect(timeline.items[1]).toMatchObject({ kind: 'follow-up', eventId: 2, deliveryEventId: 4 })

  const committed = buildRunTimeline(run, [...records, event(9, 'reasoning', 3)], undefined, null)
  expect(committed.items.at(-1)).toMatchObject({
    id: 3,
    firstEventId: 9,
    records: [{ id: 9 }],
  })
})

it('keeps a model request linked across text and follow-up boundaries', () => {
  const records = [
    { ...event(1, 'inference_started', 1), modelRequestId: 1 },
    event(2, 'text'),
    event(3, 'follow_up_delivered', undefined, undefined, 'f'),
    { ...event(4, 'reasoning', 2), modelRequestId: 1 },
    { ...event(5, 'inference_finished', 1), modelRequestId: 1, text: 'completed' },
    { ...event(6, 'tool_call', 2, 'a'), modelRequestId: 1 },
  ]
  const pending = buildRunTimeline(run, records.slice(0, 3), undefined, preview)
  expect(pending.previewActivityId).toBe(2)
  expect(pending.items.at(-1)).toMatchObject({
    groups: [{ modelRequestId: 1, preview }],
  })
  const timeline = buildRunTimeline(run, records, undefined, null)
  expect(timeline.items).toMatchObject([
    {
      kind: 'activity',
      id: 1,
      groups: [{ modelRequestId: 1, inference: { state: 'completed' } }],
    },
    { kind: 'assistant', eventId: 2 },
    { kind: 'follow-up', deliveryEventId: 3 },
    {
      kind: 'activity',
      id: 2,
      groups: [
        {
          modelRequestId: 1,
          inference: { state: 'completed' },
          records: [{ id: 4 }, { id: 6 }],
        },
      ],
    },
  ])
})

it('keeps separate requests in a single server-assigned Activity', () => {
  const records = [
    { ...event(1, 'inference_started', 1), modelRequestId: 1 },
    { ...event(2, 'inference_finished', 1), modelRequestId: 1, text: 'failed' },
    { ...event(3, 'inference_started', 1), modelRequestId: 3 },
    { ...event(4, 'inference_finished', 1), modelRequestId: 3, text: 'completed' },
    { ...event(5, 'tool_call', 1, 'a'), modelRequestId: 3 },
    event(6, 'text'),
    { ...event(7, 'inference_started', 2), modelRequestId: 7 },
  ]
  const timeline = buildRunTimeline(run, records, undefined, null)
  expect(timeline.items).toMatchObject([
    {
      kind: 'activity',
      id: 1,
      groups: [
        { modelRequestId: 1, inference: { state: 'failed' } },
        { modelRequestId: 3, inference: { state: 'completed' } },
      ],
    },
    { kind: 'assistant', eventId: 6 },
    { kind: 'activity', id: 2, groups: [{ modelRequestId: 7 }] },
  ])
})
