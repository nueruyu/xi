import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { SessionListItem } from '@/domain/session'
import { queryKeys, sessionQueries } from '@/application/queries'
import { useSessionGateway } from '@/application/gateway-context'
import type { CachedSession } from '@/application/session-cache'

export function useSessions() {
  const gateway = useSessionGateway()
  return useQuery(sessionQueries.list(gateway))
}

export function useCreateSession() {
  const gateway = useSessionGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ environmentId, title }: { environmentId: string; title: string }) =>
      gateway.createSession(environmentId, title),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}

export function useRenameSession() {
  const gateway = useSessionGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => gateway.renameSession(id, title),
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
  const gateway = useSessionGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => gateway.deleteSession(id),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.sessions }),
  })
}
