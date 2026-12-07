import { expect, it } from 'vitest'
import { buildRunHistories, buildRunTimeline, type HistoryRecord } from '@/domain/history'

function event(id: number, kind: string, toolCallId?: string): HistoryRecord {
  return { id, kind, runId: 'r', text: 'shell', toolCallId, detail: null, repository: null }
}

it('keeps chronological activity boundaries while associating tool outcomes across them', () => {
  const records = buildRunHistories([
    event(1, 'tool_call', 'a'),
    event(2, 'follow_up_accepted'),
    event(3, 'reasoning'),
    event(4, 'follow_up_delivered'),
    event(5, 'tool_error', 'a'),
    event(6, 'tool_call', 'b'),
    event(7, 'text'),
    event(8, 'usage_updated'),
  ]).get('r')!
  const timeline = buildRunTimeline(records, undefined, true)
  expect(
    timeline.map((item) =>
      item.kind === 'activity'
        ? [item.afterEventId, item.records.map((record) => record.id)]
        : item.event.id,
    ),
  ).toEqual([[0, [1]], 2, [2, [3]], 4, [4, [6]], 7, [7, []]])
  expect(timeline[0]).toMatchObject({ records: [{ id: 1, result: { id: 5 } }] })
  const committed = buildRunTimeline([...records, event(9, 'reasoning')], undefined, false)
  expect(committed.at(-1)).toMatchObject({ afterEventId: 7, records: [{ id: 9 }] })
})
