import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import type { reviewChanges } from './activity'

function changeScopes(runs: readonly Run[], changes: ReturnType<typeof reviewChanges>) {
  return [
    { value: '', label: 'Workspace since session start' },
    ...runs
      .flatMap((run, index) => {
        if (!changes.runs.has(run.id)) return []
        const prompt = run.prompt.trim().replace(/\s+/g, ' ')
        return [
          {
            value: run.id,
            label: `Run ${index + 1} · ${prompt.length > 60 ? prompt.slice(0, 59) + '…' : prompt}`,
          },
        ]
      })
      .reverse(),
  ]
}

export function useReviewSelection(
  runs: readonly Run[],
  changes: ReturnType<typeof reviewChanges>,
) {
  const [run, select] = useState<string | null>(null)
  const diffs = (run && changes.runs.get(run)) || changes.workspace
  const scopes = useMemo(() => changeScopes(runs, changes), [runs, changes])
  return { run, select, diffs, scopes }
}
