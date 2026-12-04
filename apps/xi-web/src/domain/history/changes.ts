import type { HistoryRecord } from './models'

export function collectChanges(events: readonly HistoryRecord[]) {
  const workspace = new Map<string, HistoryRecord>()
  const runs = new Map<string, Map<string, HistoryRecord>>()
  for (const event of events) {
    const repo = event.repository
    if (!repo) continue
    if (['diff', 'diff_summary', 'diff_unavailable'].includes(event.kind)) {
      workspace.set(repo, event)
      continue
    }
    if (['run_diff', 'run_diff_summary', 'run_diff_unavailable'].includes(event.kind)) {
      const snapshot = runs.get(event.runId) ?? new Map<string, HistoryRecord>()
      snapshot.set(repo, resolveRunChange(event, workspace.get(repo)))
      runs.set(event.runId, snapshot)
    }
  }
  return { workspace, runs }
}

function resolveRunChange(event: HistoryRecord, workspace?: HistoryRecord): HistoryRecord {
  if (event.kind !== 'run_diff' || event.detail !== 'workspace') return event
  if (workspace?.runId === event.runId && workspace.kind === 'diff') return workspace
  return {
    ...event,
    kind: 'run_diff_unavailable',
    text: 'The associated workspace snapshot is unavailable.',
  }
}
