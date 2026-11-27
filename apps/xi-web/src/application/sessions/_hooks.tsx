import { createContext, useContext, useEffect, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { Publication } from '@/domain/session'
import { appendActivity } from './_activity'
import type { SessionDetail, SessionGateway } from './_gateway'

const Gateway = createContext<SessionGateway | null>(null)
const listKey = ['sessions'] as const
const detailKey = (id: string) => ['session', id] as const
const runTransitions = new Set(['queued', 'started', 'stopping', 'stopped', 'completed', 'failed', 'interrupted'])

export function SessionProvider({ gateway, children }: { gateway: SessionGateway; children: ReactNode }) {
  return <Gateway.Provider value={gateway}>{children}</Gateway.Provider>
}

function useGateway() {
  const gateway = useContext(Gateway)
  if (!gateway) throw new Error('Session gateway was not configured.')
  return gateway
}

export function useSessions() {
  const gateway = useGateway()
  return useQuery({ queryKey: listKey, queryFn: () => gateway.listSessions() })
}

export function useSession(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  const query = useQuery({
    queryKey: detailKey(id),
    queryFn: async () => {
      const snapshot = await gateway.getSession(id)
      const pending = client.getQueryData<SessionDetail>(detailKey(id))?.events ?? []
      const cursor = snapshot.events.at(-1)?.id ?? 0
      return {
        ...snapshot,
        events: [...snapshot.events, ...pending.filter((event) => event.id > cursor)],
      }
    },
  })
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const key = detailKey(id)
    const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
    return gateway.subscribe(id, after, (event) => {
      client.setQueryData<SessionDetail>(key, (data) =>
        data ? { ...data, events: appendActivity(data.events, event) } : data,
      )
      if (runTransitions.has(event.kind)) void client.invalidateQueries({ queryKey: key })
    })
  }, [client, gateway, id, ready])
  return query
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

export function useDeleteSession() {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => gateway.deleteSession(id),
    onSuccess: () => client.invalidateQueries({ queryKey: listKey }),
  })
}

export function useSendMessage(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ text, publication }: { text: string; publication?: Publication }) =>
      gateway.sendMessage(id, text, publication),
    onSuccess: () => client.invalidateQueries({ queryKey: detailKey(id) }),
  })
}

export function useSendFollowUp(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ runId, text }: { runId: string; text: string }) => gateway.sendFollowUp(id, runId, text),
    onSuccess: () => client.invalidateQueries({ queryKey: detailKey(id) }),
    onError: () => client.invalidateQueries({ queryKey: detailKey(id) }),
  })
}

export function useStopRun(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.stopRun(id, runId),
    onSettled: () => client.invalidateQueries({ queryKey: detailKey(id) }),
  })
}
