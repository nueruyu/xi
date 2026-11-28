import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import type { ApprovalDecision, PublicationScope } from '@/domain/run'
import type { SessionListItem } from '@/domain/session'
import { appendActivity } from './activity'
import { clearStoredSubmission, type InstructionDraft } from './draft'
import type { SessionConnection, SessionDetail, SessionGateway } from './gateway'

const Gateway = createContext<SessionGateway | null>(null)
const listKey = ['sessions'] as const
const detailKey = (id: string) => ['session', id] as const
const runTransitions = new Set(['queued', 'started', 'stopping', 'stopped', 'cancelled', 'completed', 'failed', 'interrupted', 'follow_up_accepted', 'follow_up_delivered'])

async function refreshRuns(gateway: SessionGateway, client: QueryClient, id: string) {
  try {
    const runs = await client.fetchQuery({
      queryKey: ['session-runs', id],
      queryFn: () => gateway.getSessionRuns(id),
    })
    client.setQueryData<SessionDetail>(detailKey(id), (current) =>
      current ? { ...current, runs } : current,
    )
  } catch {
    await client.invalidateQueries({ queryKey: detailKey(id) })
  }
}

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
  return useQuery({
    queryKey: listKey, queryFn: () => gateway.listSessions(), refetchInterval: 3000,
  })
}

export function useSession(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  const [streamAttempt, setStreamAttempt] = useState(0)
  const [connection, setConnection] = useState<SessionConnection>('connecting')
  // The frame already refreshes the lightweight session list. Observe its cache
  // so an external rename does not require another transcript download.
  const list = useQuery({
    queryKey: listKey, queryFn: () => gateway.listSessions(), enabled: false,
    select: sessions => sessions.find(item => item.id === id),
  })
  const summary = list.data
  const query = useQuery({
    queryKey: detailKey(id),
    refetchInterval: connection === 'disconnected' ? 2000 : false,
    queryFn: async () => {
      const snapshot = await gateway.getSession(id)
      const pending = client.getQueryData<SessionDetail>(detailKey(id))?.events ?? []
      const cursor = snapshot.events.at(-1)?.id ?? 0
      return {
        ...snapshot,
        events: pending.filter(event => event.id > cursor).reduce(appendActivity, snapshot.events),
      }
    },
  })
  const ready = query.data !== undefined
  useEffect(() => {
    if (!ready) return
    const key = detailKey(id)
    const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
    let alive = true
    let syncing = false
    let dirty = false
    async function sync() {
      syncing = true
      while (dirty && alive) {
        dirty = false
        await refreshRuns(gateway, client, id)
      }
      syncing = false
    }
    const unsubscribe = gateway.subscribe(id, after, (event) => {
      client.setQueryData<SessionDetail>(key, (data) =>
        data ? { ...data, events: appendActivity(data.events, event) } : data,
      )
      if (runTransitions.has(event.kind)) {
        dirty = true
        if (!syncing) void sync()
      }
    }, setConnection)
    return () => {
      alive = false
      unsubscribe()
    }
  }, [client, gateway, id, ready, streamAttempt])

  // A proxy can leave an apparently live stream open after an API restart.
  // Allow normal SSE delivery to catch up, then reconnect from the saved cursor.
  const serverCursor = summary?.lastEventId ?? 0
  const receivedCursor = query.data?.events.at(-1)?.id ?? 0
  useEffect(() => {
    if (!ready || serverCursor <= receivedCursor) return
    const timer = window.setTimeout(() => setStreamAttempt(attempt => attempt + 1), 1500)
    return () => window.clearTimeout(timer)
  }, [ready, receivedCursor, serverCursor, list.dataUpdatedAt])
  const detail = query.data
  const data = detail && summary && detail.session.title !== summary.title
    ? { ...detail, session: { ...detail.session, title: summary.title } }
    : detail
  return { ...query, data, connection }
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
    onSuccess: session => {
      client.setQueryData<SessionDetail>(detailKey(session.id), current => current && {
        ...current, session: { ...current.session, title: session.title },
      })
      client.setQueryData<readonly SessionListItem[]>(listKey, current => current?.map(item =>
        item.id === session.id ? { ...item, title: session.title } : item))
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

export function useSendMessage(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (draft: InstructionDraft) => gateway.sendMessage(id, draft.text, draft.submissionId),
    onSuccess: (_, draft) => {
      clearStoredSubmission(id, draft.submissionId)
      return refreshRuns(gateway, client, id)
    },
  })
}

export function useSendFollowUp(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: ({ runId, draft }: { runId: string; draft: InstructionDraft }) =>
      gateway.sendFollowUp(id, runId, draft.text, draft.submissionId),
    onSuccess: (_, { draft }) => {
      clearStoredSubmission(id, draft.submissionId)
      return refreshRuns(gateway, client, id)
    },
    onError: () => refreshRuns(gateway, client, id),
  })
}

export function useCancelQueuedRun(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.cancelQueuedRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}

export function useStopRun(id: string) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (runId: string) => gateway.stopRun(id, runId),
    onSettled: () => refreshRuns(gateway, client, id),
  })
}


export function useSessionEvent(id: string, eventId: number) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['session-event', id, eventId],
    queryFn: () => gateway.getEvent(id, eventId),
    staleTime: Infinity,
  })
}

export function useSessionPatch(id: string, eventId: number) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['session-patch', id, eventId],
    queryFn: () => gateway.getPatch(id, eventId),
    staleTime: Infinity,
  })
}

export function usePublicationDiff(sessionId: string, approvalId: string, open: boolean) {
  const gateway = useGateway()
  return useQuery({
    queryKey: ['publication-diff', sessionId, approvalId],
    queryFn: () => gateway.getPublicationDiff(sessionId, approvalId),
    enabled: open,
  })
}

export function usePublicationApprovals(id: string, active: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  const queryKey = ['publication-approvals', id] as const
  const query = useQuery({
    queryKey,
    queryFn: () => gateway.getPublicationApprovals(id),
    refetchInterval: ({ state }) => {
      if (active) return 500
      return state.data?.grants.length || state.data?.pending.length ? 3000 : false
    },
  })
  const wasActive = useRef(active)
  useEffect(() => {
    // A different client can grant permission immediately before the run ends.
    if (wasActive.current && !active) void client.invalidateQueries({ queryKey: ['publication-approvals', id] })
    wasActive.current = active
  }, [active, id, client])
  const refresh = () => client.invalidateQueries({ queryKey })
  const decide = useMutation({
    mutationFn: ({ approvalId, decision }: { approvalId: string; decision: ApprovalDecision }) =>
      gateway.decidePublication(id, approvalId, decision),
    onSettled: refresh,
  })
  const revoke = useMutation({
    mutationFn: (scope: PublicationScope) => gateway.revokePublication(id, scope),
    onSettled: refresh,
  })
  return { query, decide, revoke }
}
