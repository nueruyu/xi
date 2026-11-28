import { useMemo, useState } from 'react'
import type { Run } from '@/domain/run'
import type { reviewChanges } from '@/domain/history'

import { changeScopes } from './change-scopes'

export function useReviewSelection(
  runs: readonly Run[],
  changes: ReturnType<typeof reviewChanges>,
) {
  const [run, select] = useState<string | null>(null)
  const diffs = (run && changes.runs.get(run)) || changes.workspace
  const scopes = useMemo(() => changeScopes(runs, changes), [runs, changes])
  return { run, select, diffs, scopes }
}
