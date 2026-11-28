import type { Activity } from '@/domain/run'

export function reviewChanges(events: readonly Activity[]) {
  const workspace = new Map<string, Activity>()
  const runs = new Map<string, Map<string, Activity>>()
  for (const event of events) {
    const repo = event.repository
    if (!repo) continue
    if (event.kind === 'diff' || event.kind === 'diff_unavailable') {
      workspace.set(repo, event)
    } else if (event.kind === 'run_diff' || event.kind === 'run_diff_unavailable') {
      const snapshot = runs.get(event.runId) ?? new Map<string, Activity>()
      let change = event
      if (event.kind === 'run_diff' && event.detail === 'workspace') {
        const sameRun = workspace.get(repo)
        change =
          sameRun?.runId === event.runId && sameRun.kind === 'diff'
            ? sameRun
            : {
                ...event,
                kind: 'run_diff_unavailable',
                text: 'The associated workspace snapshot is unavailable.',
              }
      }
      snapshot.set(repo, change)
      runs.set(event.runId, snapshot)
    }
  }
  return { workspace, runs }
}
