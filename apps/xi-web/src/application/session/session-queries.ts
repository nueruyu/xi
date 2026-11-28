import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { SessionListItem } from '@/domain/session'
import type { SessionDetail } from './gateway'
import { useGateway } from './provider'
import { detailKey, listKey } from './session-cache'

export function useSessions() {
  const gateway = useGateway()
  return useQuery({
    queryKey: listKey,
    queryFn: () => gateway.listSessions(),
    refetchInterval: 3000,
  })
}

export function useCreateSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ environmentId, title }: { environmentId: string; title: string }) =>
      gateway.createSession(environmentId, title),
    onSuccess: () => client.invalidateQueries({ queryKey: listKey }),
  })
}

export function useRenameSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ id, title }: { id: string; title: string }) => gateway.renameSession(id, title),
    onSuccess: (session) => {
      client.setQueryData<SessionDetail>(
        detailKey(session.id),
        (current) =>
          current && {
            ...current,
            session: { ...current.session, title: session.title },
          },
      )
      client.setQueryData<readonly SessionListItem[]>(listKey, (current) =>
        current?.map((item) => (item.id === session.id ? { ...item, title: session.title } : item)),
      )
      return client.invalidateQueries({ queryKey: listKey })
    },
  })
}

export function useDeleteSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => gateway.deleteSession(id),
    onSuccess: () => client.invalidateQueries({ queryKey: listKey }),
  })
}
