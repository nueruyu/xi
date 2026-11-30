import type { MessageTextPart, SessionHistoryGateway, SessionSnapshot } from '@/application/ports'
import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { MessageRef, Activity } from '@/domain/history'
import type { SessionExportFile } from '@/application/history'
import type { CachedSession } from '@/application/session-cache'

const historyCatchUpPollMs = 2000

export const historyQueries = {
  snapshot: (
    gateway: Pick<SessionHistoryGateway, 'getSnapshot'>,
    id: string,
    reconcile: (snapshot: SessionSnapshot) => CachedSession,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionSnapshot(id),
      queryFn: async () => reconcile(await gateway.getSnapshot(id)),
    }),

  conversationSearch: (
    gateway: SessionHistoryGateway,
    id: string,
    reconcile: (snapshot: SessionSnapshot) => SessionSnapshot,
  ) =>
    queryOptions({
      queryKey: queryKeys.conversationSearch(id),
      queryFn: async () => reconcile(await gateway.getSnapshot(id, 'search')),
      refetchOnWindowFocus: false,
    }),

  runActivity: (id: string, runIds: readonly string[], load: () => Promise<readonly Activity[]>) =>
    queryOptions({
      queryKey: queryKeys.runActivity(id, runIds),
      queryFn: load,
      staleTime: Infinity,
    }),

  sessionExport: (id: string, load: () => Promise<SessionExportFile>) =>
    queryOptions({
      queryKey: queryKeys.sessionExport(id),
      queryFn: load,
      gcTime: 0,
      refetchOnMount: 'always',
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    }),

  catchUp: (id: string, load: (signal: AbortSignal) => Promise<number>) =>
    queryOptions({
      queryKey: queryKeys.catchUp(id),
      refetchInterval: historyCatchUpPollMs,
      queryFn: ({ signal }) => load(signal),
    }),
  tools: (id: string, marker: Activity, load: () => Promise<readonly Activity[]>) =>
    queryOptions({
      queryKey: queryKeys.tools(id, marker.runId, marker.id),
      staleTime: Infinity,
      queryFn: load,
    }),
  messageText: (
    gateway: SessionHistoryGateway,
    id: string,
    ids: readonly MessageRef[],
    part: MessageTextPart,
    hydrate: (values: ReadonlyMap<MessageRef, string | null>) => void,
  ) =>
    queryOptions({
      queryKey: queryKeys.messageText(id, ids, part),
      enabled: ids.length > 0,
      queryFn: async () => {
        const values = await (part === 'characters'
          ? gateway.getMessageCharacters(id, ids)
          : gateway.getMessageBodies(id, ids))
        if (
          !ids.every(
            (key) =>
              typeof values.get(key) === 'string' ||
              (part === 'characters' && values.get(key) === null),
          )
        )
          throw new Error('Incomplete message history.')
        hydrate(values)
        return ids.length
      },
    }),
  event: (gateway: SessionHistoryGateway, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.event(id, eventId),
      queryFn: () => gateway.getEvent(id, eventId),
      staleTime: Infinity,
    }),
  patch: (gateway: SessionHistoryGateway, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.patch(id, eventId),
      queryFn: () => gateway.getPatch(id, eventId),
      staleTime: Infinity,
    }),
}
