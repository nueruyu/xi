import { useMemo } from 'react'
import { useSessions } from '@/application/queries'
import type { SessionListItem } from '@/domain/session'

export function useSessionCatalog() {
  const query = useSessions()
  const groups = useMemo(() => {
    const byEnvironment = new Map<string, SessionListItem[]>()
    for (const session of query.data ?? []) {
      const group = byEnvironment.get(session.environmentId)
      if (group) group.push(session)
      else byEnvironment.set(session.environmentId, [session])
    }
    return byEnvironment
  }, [query.data])
  return {
    items: query.data ?? [],
    groups,
    loading: query.isLoading,
    loaded: query.isSuccess,
    error: query.error?.message,
  }
}
