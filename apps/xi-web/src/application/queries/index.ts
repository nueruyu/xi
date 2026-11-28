import { queryOptions } from '@tanstack/react-query'
import type { EnvironmentGateway } from '@/application/environment'
import type { CachedSession, SessionDetail, WorkbenchGateway } from '@/application/workbench'
import type { Activity, MessageRef } from '@/domain/run'

export const queryKeys = {
  environments: ['environments'] as const,
  sessions: ['sessions'] as const,
  sessionDetail: (id: string) => ['session', id] as const,
  runs: (id: string) => ['session-runs', id] as const,
  policy: (id: string) => ['repository-policy', id] as const,
  catchUp: (id: string) => ['session-catch-up', id] as const,
  tools: (id: string, runId: string, eventId: number) => ['run-tools', id, runId, eventId] as const,
  messageText: (id: string, refs: readonly MessageRef[], characters: boolean) =>
    [characters ? 'message-characters' : 'message-bodies', id, refs] as const,
  event: (id: string, eventId: number) => ['session-event', id, eventId] as const,
  patch: (id: string, eventId: number) => ['session-patch', id, eventId] as const,
  approvals: (id: string) => ['publication-approvals', id] as const,
  publicationDiff: (id: string, approvalId: string) =>
    ['publication-diff', id, approvalId] as const,
}

export const environmentQueries = {
  list: (gateway: EnvironmentGateway) =>
    queryOptions({
      queryKey: queryKeys.environments,
      queryFn: () => gateway.listEnvironments(),
    }),
}

export const sessionQueries = {
  list: (gateway: WorkbenchGateway) =>
    queryOptions({
      queryKey: queryKeys.sessions,
      queryFn: () => gateway.listSessions(),
      refetchInterval: 3000,
    }),
  policy: (gateway: WorkbenchGateway, id: string) =>
    queryOptions({
      queryKey: queryKeys.policy(id),
      queryFn: () => gateway.getRepositoryPolicy(id),
    }),
  detail: (
    gateway: WorkbenchGateway,
    id: string,
    reconcile: (snapshot: SessionDetail) => CachedSession,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionDetail(id),
      queryFn: async () => reconcile(await gateway.getSession(id)),
    }),
  runs: (gateway: WorkbenchGateway, id: string, cached: () => CachedSession | undefined) =>
    queryOptions({
      queryKey: queryKeys.runs(id),
      queryFn: async () => {
        // Events seen before this request are already committed on the server.
        const snapshot = cached()
        const cursor = snapshot?.events.at(-1)?.id ?? 0
        return { ...(await gateway.getSessionRuns(id, snapshot?.runsCursor)), cursor }
      },
    }),
}

export const historyQueries = {
  catchUp: (id: string, load: (signal: AbortSignal) => Promise<number>) =>
    queryOptions({
      queryKey: queryKeys.catchUp(id),
      refetchInterval: 2000,
      queryFn: ({ signal }) => load(signal),
    }),
  tools: (gateway: WorkbenchGateway, id: string, marker: Activity) =>
    queryOptions({
      queryKey: queryKeys.tools(id, marker.runId, marker.id),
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
        if (events.length !== Number(marker.text))
          throw new Error('Tool activity changed. Refresh the session.')
        return events
      },
    }),
  messageText: (
    gateway: WorkbenchGateway,
    id: string,
    ids: readonly MessageRef[],
    characters: boolean,
    hydrate: (values: ReadonlyMap<MessageRef, string | null>) => void,
  ) =>
    queryOptions({
      queryKey: queryKeys.messageText(id, ids, characters),
      enabled: ids.length > 0,
      queryFn: async () => {
        const values = await (characters
          ? gateway.getMessageCharacters(id, ids)
          : gateway.getMessageBodies(id, ids))
        if (
          !ids.every(
            (key) =>
              typeof values.get(key) === 'string' || (characters && values.get(key) === null),
          )
        )
          throw new Error('Incomplete message history.')
        hydrate(values)
        return ids.length
      },
    }),
  event: (gateway: WorkbenchGateway, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.event(id, eventId),
      queryFn: () => gateway.getEvent(id, eventId),
      staleTime: Infinity,
    }),
  patch: (gateway: WorkbenchGateway, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.patch(id, eventId),
      queryFn: () => gateway.getPatch(id, eventId),
      staleTime: Infinity,
    }),
}

export const publicationQueries = {
  diff: (gateway: WorkbenchGateway, id: string, approvalId: string) =>
    queryOptions({
      queryKey: queryKeys.publicationDiff(id, approvalId),
      queryFn: () => gateway.getPublicationDiff(id, approvalId),
    }),
  approvals: (gateway: WorkbenchGateway, id: string, active: boolean) =>
    queryOptions({
      queryKey: queryKeys.approvals(id),
      queryFn: () => gateway.getPublicationApprovals(id),
      refetchInterval: ({ state }) => {
        if (active) return 500
        return state.data?.grants.length || state.data?.pending.length ? 3000 : false
      },
    }),
}
