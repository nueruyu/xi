import type { Activity } from './models'

export function reviewChanges(events: readonly Activity[]) {
  const workspace = new Map<string, Activity>()
  const runs = new Map<string, Map<string, Activity>>()
  for (const event of events) {
    const repo = event.repository
    if (!repo) continue
    if (['diff', 'diff_summary', 'diff_unavailable'].includes(event.kind)) {
      workspace.set(repo, event)
      continue
    }
    if (['run_diff', 'run_diff_summary', 'run_diff_unavailable'].includes(event.kind)) {
      const snapshot = runs.get(event.runId) ?? new Map<string, Activity>()
      snapshot.set(repo, resolveRunChange(event, workspace.get(repo)))
      runs.set(event.runId, snapshot)
    }
  }
  return { workspace, runs }
}

function resolveRunChange(event: Activity, workspace?: Activity): Activity {
  if (event.kind !== 'run_diff' || event.detail !== 'workspace') return event
  if (workspace?.runId === event.runId && workspace.kind === 'diff') return workspace
  return {
    ...event,
    kind: 'run_diff_unavailable',
    text: 'The associated workspace snapshot is unavailable.',
  }
}
