import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { SessionListItem } from '@/domain/session'
import { queryKeys, sessionQueries } from '@/application/queries'
import { useXiApi } from '@/application/api-context'
import type { CachedSession } from '@/application/session-cache'

export function useSessions() {
  const api = useXiApi().sessions
  return useQuery(sessionQueries.list(api))
}

export function useCreateSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.create(api),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}

export function useRenameSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.rename(api),
    onSuccess: (session) => {
      client.setQueryData<CachedSession>(
        queryKeys.sessionSnapshot(session.id),
        (current) =>
          current && {
            ...current,
            session: { ...current.session, title: session.title },
          },
      )
      client.setQueryData<readonly SessionListItem[]>(queryKeys.sessions, (current) =>
        current?.map((item) => (item.id === session.id ? { ...item, title: session.title } : item)),
      )
      return client.invalidateQueries({ queryKey: queryKeys.sessions })
    },
  })
}

export function useDeleteSession() {
  const api = useXiApi().sessions
  const client = useQueryClient()
  return useMutation({
    ...sessionQueries.delete(api),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}
