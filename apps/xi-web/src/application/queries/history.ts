import type {
  ArchivedRunHistory,
  InitialConversationSnapshot,
  MessageTextPart,
  SessionHistoryGateway,
  SessionSearchEntries,
} from '@/application/ports'
import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { MessageRef, HistoryRecord, ToolHistorySummary } from '@/domain/history'
import type { SessionExportFile } from '@/application/history'
import type { CachedSession } from '@/application/session-cache'

const historyCatchUpPollMs = 2000

export const historyQueries = {
  initialSnapshot: (
    gateway: Pick<SessionHistoryGateway, 'getInitialSnapshot'>,
    id: string,
    reconcile: (snapshot: InitialConversationSnapshot) => CachedSession,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionSnapshot(id),
      queryFn: async () => reconcile(await gateway.getInitialSnapshot(id)),
    }),

  conversationSearch: (
    gateway: SessionHistoryGateway,
    id: string,
    reconcile: (entries: SessionSearchEntries) => SessionSearchEntries,
  ) =>
    queryOptions({
      queryKey: queryKeys.conversationSearch(id),
      queryFn: async () => reconcile(await gateway.readSessionSearchEntries(id)),
      refetchOnWindowFocus: false,
    }),

  archivedRunHistory: (
    id: string,
    runIds: readonly string[],
    load: () => Promise<ArchivedRunHistory>,
  ) =>
    queryOptions({
      queryKey: queryKeys.archivedRunHistory(id, runIds),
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
  tools: (id: string, summary: ToolHistorySummary, load: () => Promise<readonly HistoryRecord[]>) =>
    queryOptions({
      queryKey: queryKeys.tools(id, summary.runId, summary.throughEventId),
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
