import type { Run } from '@/domain/run'
import type { reviewChanges } from '@/domain/history'

const promptLabelLength = 60

export function changeScopes(runs: readonly Run[], changes: ReturnType<typeof reviewChanges>) {
  return [
    { value: '', label: 'Workspace since session start' },
    ...runs
      .flatMap((run, index) => {
        if (!changes.runs.has(run.id)) return []
        const prompt = run.prompt.trim().replace(/\s+/g, ' ')
        return [
          {
            value: run.id,
            label: `Run ${index + 1} · ${prompt.length > promptLabelLength ? prompt.slice(0, promptLabelLength - 1) + '…' : prompt}`,
          },
        ]
      })
      .reverse(),
  ]
}
