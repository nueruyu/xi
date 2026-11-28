import type { Activity } from './models'

export function reviewChanges(events: readonly Activity[]) {
  const workspace = new Map<string, Activity>()
  const runs = new Map<string, Map<string, Activity>>()
  for (const event of events) {
    const repo = event.repository
    if (!repo) continue
    if (event.kind === 'diff' || event.kind === 'diff_unavailable') {
      workspace.set(repo, event)
      continue
    }
    if (event.kind === 'run_diff' || event.kind === 'run_diff_unavailable') {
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
