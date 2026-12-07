import type { FollowUp, Run } from '@/domain/run'
import type { ToolHistoryCounts, ToolHistorySummary } from './models'
import { isRunActivity, type RunHistory, type RunHistoryRecord } from './run-history'

const hiddenKinds = new Set([
  'queued',
  'started',
  'usage_updated',
  'workspace',
  'diff',
  'diff_unavailable',
  'diff_summary',
  'run_diff',
  'run_diff_summary',
  'run_diff_unavailable',
  'follow_up_accepted',
])

export interface FollowUpMessage {
  input: FollowUp
  eventId?: number
}

type ActivityItem = {
  kind: 'activity'
  afterEventId: number
  records: RunHistoryRecord[]
  counts?: ToolHistoryCounts
  archived: boolean
}

export type RunTimelineItem =
  | ActivityItem
  | { kind: 'event'; event: RunHistoryRecord }
  | (FollowUpMessage & { kind: 'follow-up'; deliveryEventId: number })

function itemPosition(item: RunTimelineItem) {
  if (item.kind === 'activity') return item.afterEventId
  if (item.kind === 'follow-up') return item.deliveryEventId
  return item.event.id
}

export function buildRunTimeline(
  run: Run,
  records: RunHistory,
  summary: ToolHistorySummary | undefined,
  hasActivityPreview: boolean,
) {
  const activities = new Map<number, ActivityItem>()
  function group(afterEventId: number) {
    const existing = activities.get(afterEventId)
    if (existing) return existing
    const item: ActivityItem = { kind: 'activity', afterEventId, records: [], archived: false }
    activities.set(afterEventId, item)
    return item
  }

  // Deferred summaries and live/loaded entries share the server's group IDs.
  if (summary) {
    for (const { afterEventId, counts } of summary.groups ?? [
      { afterEventId: 0, counts: summary.counts },
    ]) {
      Object.assign(group(afterEventId), { archived: true, counts })
    }
  }

  const items: RunTimelineItem[] = []
  const inputs = new Map(run.followUps.map((input) => [input.id, input]))
  const accepted = new Map<string, number>()
  const delivered = new Set<string>()
  for (const record of records) {
    if (record.kind === 'follow_up_accepted' && record.detail) {
      accepted.set(record.detail, record.id)
    }
  }

  let current = 0
  for (const record of records) {
    const anchor = record.activityAfterEventId ?? 0
    current = Math.max(current, anchor)
    if (isRunActivity(record)) {
      group(anchor).records.push(record)
    } else if (record.kind === 'follow_up_delivered') {
      const id = record.detail
      if (!id || delivered.has(id)) continue
      delivered.add(id)
      const input = inputs.get(id)
      if (input)
        items.push({
          kind: 'follow-up',
          input,
          eventId: accepted.get(id) ?? record.id,
          deliveryEventId: record.id,
        })
    } else if (!hiddenKinds.has(record.kind)) {
      items.push({ kind: 'event', event: record })
    }
  }

  if (hasActivityPreview) group(current)
  items.push(...activities.values())
  items.sort(
    (a, b) =>
      itemPosition(a) - itemPosition(b) ||
      Number(a.kind === 'activity') - Number(b.kind === 'activity'),
  )
  const pendingFollowUps = run.followUps
    .filter((input) => !delivered.has(input.id))
    .map((input) => ({ input, eventId: accepted.get(input.id) }))

  return { items, pendingFollowUps, previewAfterEventId: hasActivityPreview ? current : null }
}
