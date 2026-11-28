import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import type { Activity, ApprovalDecision, MessageRef, PublicationScope } from '@/domain/run'
import type { SessionListItem } from '@/domain/session'
import { applyMessageText, retainInstructionText } from './message-text'
import { appendActivity, retainLoadedTools } from './activity'
import { clearStoredSubmission, type InstructionDraft } from './draft'
import type { SessionConnection, SessionDetail, SessionGateway } from './gateway'

type CachedSession = SessionDetail & { runsCursor?: number }

const Gateway = createContext<SessionGateway | null>(null)
const listKey = ['sessions'] as const
const detailKey = (id: string) => ['session', id] as const
const runTransitions = new Set(['queued', 'started', 'stopping', 'stopped', 'cancelled', 'completed', 'failed', 'interrupted', 'follow_up_accepted', 'follow_up_delivered'])

async function refreshRuns(gateway: SessionGateway, client: QueryClient, id: string) {
  try {
    const { runs, partial, cursor } = await client.fetchQuery({
      queryKey: ['session-runs', id],
      queryFn: async () => {
        // Every event seen before this request is already committed on the server.
        const snapshot = client.getQueryData<CachedSession>(detailKey(id))
        const cursor = snapshot?.events.at(-1)?.id ?? 0
        return { ...await gateway.getSessionRuns(id, snapshot?.runsCursor), cursor }
      },
    })
    client.setQueryData<CachedSession>(detailKey(id), current => {
      if (!current || (current.runsCursor ?? 0) > cursor) return current
      if (!partial) return { ...current, runs, runsCursor: cursor }
      const remaining = new Map(runs.map(run => [run.id, run]))
      const updated = current.runs.map(run => {
        const changed = remaining.get(run.id)
        remaining.delete(run.id)
        return changed ?? run
      })
      return { ...current, runs: [...updated, ...remaining.values()], runsCursor: cursor }
    })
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

export function useRepositoryPolicy(id: string, open: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  const queryKey = ['repository-policy', id] as const
  const query = useQuery({ queryKey, queryFn: () => gateway.getRepositoryPolicy(id), enabled: open })
  const save = useMutation({
    mutationFn: (text: string) => gateway.saveRepositoryPolicy(id, text),
    onSuccess: data => client.setQueryData(queryKey, data),
  })
  return { query, save }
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
    refetchInterval: connection === 'disconnected' && summary?.lastEventId === undefined ? 2000 : false,
    queryFn: async () => {
      const snapshot = await gateway.getSession(id)
      const current = client.getQueryData<CachedSession>(detailKey(id))
      const cursor = snapshot.events.at(-1)?.id ?? 0
      const events = snapshot.events.slice()
      if (current && events.some(event => event.textDeferred)) {
        const loaded = new Map(current.events.filter(e => (!e.textDeferred || e.searchCharacters !== undefined) && (e.kind === 'text' || e.kind === 'completed')).map(e => [e.id, e]))
        for (let i = 0; i < events.length; i++) {
          if (events[i].textDeferred) events[i] = loaded.get(events[i].id) ?? events[i]
        }
      }
      const pending = current?.events.filter(event => event.id > cursor) ?? []
      const newerRuns = current?.runsCursor !== undefined && current.runsCursor > cursor
      return {
        ...snapshot,
        runs: newerRuns ? current.runs : current ? retainInstructionText(snapshot.runs, current.runs) : snapshot.runs,
        runsCursor: newerRuns ? current.runsCursor : cursor,
        events: pending.reduce(appendActivity, current ? retainLoadedTools(events, current.events) : events),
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

  const serverCursor = summary?.lastEventId ?? 0
  const receivedCursor = query.data?.events.at(-1)?.id ?? 0
  useQuery({
    queryKey: ['session-catch-up', id],
    enabled: ready && connection === 'disconnected' && serverCursor > receivedCursor,
    refetchInterval: 2000,
    queryFn: async ({ signal }) => {
      const key = detailKey(id)
      const after = client.getQueryData<SessionDetail>(key)?.events.at(-1)?.id ?? 0
      let cursor = after
      let refresh = false
      try {
        while (!signal.aborted && cursor < serverCursor) {
          const page = await gateway.getActivityPage(id, cursor)
          if (signal.aborted) break
          if (page === null) {
            await client.invalidateQueries({ queryKey: key })
            break
          }
          const next = page.at(-1)?.id ?? cursor
          if (next <= cursor) break
          cursor = next
          refresh ||= page.some(event => runTransitions.has(event.kind))
          client.setQueryData<SessionDetail>(key, data => data && {
            ...data, events: page.reduce(appendActivity, data.events),
          })
        }
      } finally {
        if (refresh && !signal.aborted) await refreshRuns(gateway, client, id)
      }
      if (cursor > after && !signal.aborted) setStreamAttempt(attempt => attempt + 1)
      return cursor
    },
  })
  // A proxy may also keep a dead stream open without reporting an error.
  useEffect(() => {
    if (!ready || connection === 'disconnected' || serverCursor <= receivedCursor) return
    const timer = window.setTimeout(() => setStreamAttempt(attempt => attempt + 1), 1500)
    return () => window.clearTimeout(timer)
  }, [ready, connection, receivedCursor, serverCursor, list.dataUpdatedAt])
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

export function useLoadRunTools(id: string, marker: Activity) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => client.fetchQuery({
      queryKey: ['run-tools', id, marker.runId, marker.id],
      staleTime: Infinity,
      queryFn: async () => {
        const events: Activity[] = []
        let cursor = 0
        while (cursor < marker.id) {
          const page = await gateway.getToolPage(id, marker.runId, cursor, marker.id)
          const next = page.at(-1)?.id ?? cursor
          if (next <= cursor || next > marker.id) throw new Error('Incomplete tool activity.')
          events.push(...page)
          cursor = next
        }
        if (events.length !== Number(marker.text)) throw new Error('Tool activity changed. Refresh the session.')
        return events
      },
    }),
  })
}

function useMessageText(id: string, ids: readonly MessageRef[], characters: boolean) {
  const gateway = useGateway()
  const client = useQueryClient()
  return useQuery({
    queryKey: [characters ? 'message-characters' : 'message-bodies', id, ids],
    enabled: ids.length > 0,
    queryFn: async () => {
      const values = characters ? await gateway.getMessageCharacters(id, ids) : await gateway.getMessageBodies(id, ids)
      if (!ids.every(key => typeof values.get(key) === 'string' || (characters && values.get(key) === null))) {
        throw new Error('Incomplete message history.')
      }
      client.setQueryData<SessionDetail>(detailKey(id), data => data && applyMessageText(data, values, characters))
      return ids.length
    },
  })
}

export function useMessageCharacters(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, true)
}

export function useMessageBodies(id: string, ids: readonly MessageRef[]) {
  return useMessageText(id, ids, false)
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
