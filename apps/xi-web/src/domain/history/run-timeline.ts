import type { FollowUp, Run } from '@/domain/run'
import type { ToolHistoryCounts, ToolHistorySummary } from './models'
import { isRunActivity, type RunHistory, type RunHistoryRecord } from './run-history'

const firstActivityId = 1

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
  id: number
  firstEventId?: number
  records: RunHistoryRecord[]
  counts?: ToolHistoryCounts
  archived: boolean
}

export type RunTimelineItem =
  | ActivityItem
  | { kind: 'event'; event: RunHistoryRecord }
  | (FollowUpMessage & { kind: 'follow-up'; deliveryEventId: number })

function itemPosition(item: RunTimelineItem) {
  if (item.kind === 'activity') return item.firstEventId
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
  let nextActivityId = firstActivityId
  function group(id: number, firstEventId?: number) {
    const existing = activities.get(id)
    if (existing) {
      if (firstEventId !== undefined) {
        existing.firstEventId = Math.min(existing.firstEventId ?? firstEventId, firstEventId)
      }
      return existing
    }
    nextActivityId = Math.max(nextActivityId, id + 1)
    const item: ActivityItem = { kind: 'activity', id, firstEventId, records: [], archived: false }
    activities.set(id, item)
    return item
  }

  // Deferred summaries and live/loaded entries share the server's group IDs.
  if (summary) {
    for (const { id, firstEventId, counts } of summary.groups ?? [
      { id: firstActivityId, firstEventId: undefined, counts: summary.counts },
    ]) {
      Object.assign(group(id, firstEventId), { archived: true, counts })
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

  for (const record of records) {
    if (isRunActivity(record)) {
      // Older servers omit Activity IDs and return one undivided group.
      group(record.activityId ?? firstActivityId, record.id).records.push(record)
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
    } else if (record.kind === 'completed' && record.finalOutputIds?.length) {
      continue
    } else if (!hiddenKinds.has(record.kind)) {
      items.push({ kind: 'event', event: record })
    }
  }

  items.push(...activities.values())
  items.sort((a, b) => {
    const left = itemPosition(a)
    const right = itemPosition(b)
    // Legacy summaries without event positions precede the known events.
    if (left === undefined) return right === undefined ? 0 : -1
    if (right === undefined) return 1
    return left - right
  })

  let previewActivityId: number | null = null
  if (hasActivityPreview) {
    const last = items.at(-1)
    if (last?.kind === 'activity') {
      previewActivityId = last.id
    } else {
      previewActivityId = nextActivityId
      // The preview has no event ID until the server records it.
      items.push(group(previewActivityId))
    }
  }
  const pendingFollowUps = run.followUps
    .filter((input) => !delivered.has(input.id))
    .map((input) => ({ input, eventId: accepted.get(input.id) }))

  return { items, pendingFollowUps, previewActivityId }
}
