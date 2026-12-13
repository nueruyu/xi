import type { FollowUp, GenerationPreview, Run } from '@/domain/run'
import type { ToolHistoryCounts, ToolHistorySummary } from './models'
import { modelRequests, type InferenceActivity } from './inference-activity'
import {
  isAssistantMessage,
  isRunActivity,
  type RunHistory,
  type RunHistoryRecord,
} from './run-history'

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

export interface RunActivityGroup {
  modelRequestId?: number
  inference?: InferenceActivity
  records: RunHistoryRecord[]
  preview: GenerationPreview | null
}

export interface RunActivityItem {
  kind: 'activity'
  id: number
  firstEventId?: number
  records: RunHistoryRecord[]
  counts?: ToolHistoryCounts
  archived: boolean
  groups: RunActivityGroup[]
}

type AssistantItem = {
  kind: 'assistant'
  key: string
  eventId?: number
  text: string
  streaming: boolean
  deferredId?: number
}

type MessageItem =
  | AssistantItem
  | { kind: 'event'; event: RunHistoryRecord }
  | (FollowUpMessage & { kind: 'follow-up'; deliveryEventId: number })

export type RunTimelineItem = MessageItem | RunActivityItem

function groupRequests(
  records: RunHistory,
  requests: ReadonlyMap<number, InferenceActivity>,
  preview: GenerationPreview | null,
  previewRequestId: number | undefined,
): RunActivityGroup[] {
  const groups = new Map<number | undefined, RunActivityGroup>()
  function group(id: number | undefined) {
    const existing = groups.get(id)
    if (existing) return existing
    const next: RunActivityGroup = {
      modelRequestId: id,
      inference: id === undefined ? undefined : requests.get(id),
      records: [],
      preview: null,
    }
    groups.set(id, next)
    return next
  }

  for (const record of records) group(record.modelRequestId).records.push(record)
  if (preview) group(previewRequestId).preview = preview
  return [...groups.values()]
}

function itemPosition(item: RunTimelineItem) {
  if (item.kind === 'activity') return item.firstEventId
  if (item.kind === 'follow-up') return item.deliveryEventId
  if (item.kind === 'assistant') return item.eventId
  return item.event.id
}

export function buildRunTimeline(
  run: Run,
  records: RunHistory,
  summary: ToolHistorySummary | undefined,
  preview: GenerationPreview | null,
) {
  const activities = new Map<number, RunActivityItem>()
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
    const item: RunActivityItem = {
      kind: 'activity',
      id,
      firstEventId,
      records: [],
      archived: false,
      groups: [],
    }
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
    } else if (isAssistantMessage(record)) {
      items.push({
        kind: 'assistant',
        key: record.outputId ? `output-${record.outputId}` : `event-${record.id}`,
        eventId: record.id,
        text: record.text,
        streaming: false,
        deferredId: record.textDeferred ? record.id : undefined,
      })
    } else if (record.kind === 'completed') {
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

  const activityPreview = preview?.kind === 'text' ? null : preview
  let previewActivityId: number | null = null
  if (activityPreview) {
    const last = items.at(-1)
    if (last?.kind === 'activity') {
      previewActivityId = last.id
    } else {
      previewActivityId = nextActivityId
      // The preview has no event ID until the server records it.
      items.push(group(previewActivityId))
    }
  }
  if (
    preview?.kind === 'text' &&
    !records.some((record) => record.outputId && record.outputId === preview.outputId)
  ) {
    items.push({
      kind: 'assistant',
      key: preview.outputId ? `output-${preview.outputId}` : 'text-preview',
      text: preview.text,
      streaming: true,
    })
  }
  const pendingFollowUps = run.followUps
    .filter((input) => !delivered.has(input.id))
    .map((input) => ({ input, eventId: accepted.get(input.id) }))

  const requests = modelRequests(records, run.status)
  let previewRequestId: number | undefined
  for (const record of records) {
    if (record.kind === 'inference_started') previewRequestId = record.modelRequestId
  }
  for (const item of activities.values()) {
    item.groups = groupRequests(
      item.records,
      requests,
      item.id === previewActivityId ? activityPreview : null,
      previewRequestId,
    )
  }
  return {
    items,
    pendingFollowUps,
    previewActivityId,
    activityPreview,
  }
}
