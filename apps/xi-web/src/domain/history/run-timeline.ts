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
])

export type RunTimelineItem =
  | {
      kind: 'activity'
      afterEventId: number
      records: RunHistory
      counts?: ToolHistoryCounts
      archived: boolean
    }
  | { kind: 'event'; event: RunHistoryRecord }

export function buildRunTimeline(
  records: RunHistory,
  summary: ToolHistorySummary | undefined,
  hasActivityPreview: boolean,
): RunTimelineItem[] {
  const archived = new Map<number, ToolHistoryCounts | undefined>(
    summary?.groups
      ? summary.groups.map((group) => [group.afterEventId, group.counts])
      : summary
        ? [[0, summary.counts]]
        : [],
  )
  const timeline: RunTimelineItem[] = []
  let afterEventId = 0
  let activity: RunHistoryRecord[] = []

  function flush(preview = false) {
    if (activity.length || archived.has(afterEventId) || preview) {
      timeline.push({
        kind: 'activity',
        afterEventId,
        records: activity,
        counts: archived.get(afterEventId),
        archived: archived.has(afterEventId),
      })
    }
    activity = []
  }

  for (const record of records) {
    if (isRunActivity(record)) {
      activity.push(record)
    } else if (!hiddenKinds.has(record.kind)) {
      flush()
      timeline.push({ kind: 'event', event: record })
      afterEventId = record.id
    }
  }
  flush(hasActivityPreview)
  return timeline
}
