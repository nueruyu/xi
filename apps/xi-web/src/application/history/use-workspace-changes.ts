import { useMemo } from 'react'
import { useSessionChangesQuery } from '@/application/queries'
import { collectChanges } from '@/domain/history'

export function useWorkspaceChanges(sessionId: string) {
  const query = useSessionChangesQuery(sessionId)
  const changes = useMemo(() => collectChanges(query.data?.events ?? []), [query.data])
  return {
    changes,
    loading: query.isLoading,
    error: query.error?.message,
    reload: () => void query.refetch(),
  }
}
