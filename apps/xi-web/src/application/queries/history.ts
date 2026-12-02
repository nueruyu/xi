import type { SessionHistoryApi } from '@xi/api-client'
import { toHistoryRecord } from '@/application/api-mapping'
import type {
  ConversationRequest,
  FullSessionHistory,
  InitialConversationSnapshot,
  MessageTextPart,
  SessionSearchEntries,
} from '@/application/read-models'
import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { MessageRef, ToolHistorySummary } from '@/domain/history'
import type { SessionExportFile } from '@/application/history'
import type { CachedSession } from '@/application/session-cache'
import { loadArchivedRunHistory } from './load-archived-run-history'
import { loadToolHistory } from './load-tool-history'
import {
  getToolPage,
  readChangeIndex,
  readConversationPage,
  readFullSessionHistory,
  readInitialSnapshot,
  readMessageText,
  readRunHistoryPage,
  readSessionSearchEntries,
} from './history-reads'

const historyCatchUpPollMs = 2000

export const historyQueries = {
  initialSnapshot: (
    api: Pick<SessionHistoryApi, 'getSession'>,
    id: string,
    reconcile: (snapshot: InitialConversationSnapshot) => CachedSession,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionSnapshot(id),
      gcTime: 0,
      queryFn: async () => reconcile(await readInitialSnapshot(api, id)),
    }),

  conversationPage: (api: SessionHistoryApi, id: string, request: ConversationRequest) =>
    queryOptions({
      queryKey: queryKeys.conversationPage(id, request),
      queryFn: () => readConversationPage(api, id, request),
      gcTime: 0,
    }),

  changeIndex: (api: SessionHistoryApi, id: string, open: boolean) =>
    queryOptions({
      queryKey: queryKeys.changesIndex(id, open),
      queryFn: () => readChangeIndex(api, id),
      enabled: open,
      gcTime: 0,
    }),

  conversationSearch: (
    api: SessionHistoryApi,
    id: string,
    reconcile: (entries: SessionSearchEntries) => SessionSearchEntries,
    enabled: boolean,
    retainIndex: boolean,
  ) =>
    queryOptions({
      queryKey: retainIndex
        ? queryKeys.conversationSearch(id)
        : queryKeys.closedConversationSearch(id),
      enabled,
      queryFn: async () => reconcile(await readSessionSearchEntries(api, id)),
      refetchOnWindowFocus: false,
      gcTime: retainIndex ? undefined : 0,
    }),

  archivedRunHistory: (api: SessionHistoryApi, id: string, runIds: readonly string[]) =>
    queryOptions({
      queryKey: queryKeys.archivedRunHistory(id, runIds),
      queryFn: () =>
        loadArchivedRunHistory(runIds, (ids, after) => readRunHistoryPage(api, id, ids, after)),
      staleTime: Infinity,
    }),

  sessionExport: (
    api: SessionHistoryApi,
    id: string,
    render: (snapshot: FullSessionHistory) => SessionExportFile,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionExport(id),
      queryFn: async () => render(await readFullSessionHistory(api, id)),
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
  tools: (
    api: Pick<SessionHistoryApi, 'getToolActivity'>,
    id: string,
    summary: ToolHistorySummary,
  ) =>
    queryOptions({
      queryKey: queryKeys.tools(id, summary.runId, summary.throughEventId),
      staleTime: Infinity,
      queryFn: () =>
        loadToolHistory(summary, (after) =>
          getToolPage(api, id, summary.runId, after, summary.throughEventId),
        ),
    }),
  messageText: (
    api: SessionHistoryApi,
    id: string,
    ids: readonly MessageRef[],
    part: MessageTextPart,
    hydrate: (values: ReadonlyMap<MessageRef, string | null>) => void,
  ) =>
    queryOptions({
      queryKey: queryKeys.messageText(id, ids, part),
      enabled: ids.length > 0,
      queryFn: async () => {
        const values = await readMessageText(api, id, ids, part)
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
  event: (api: SessionHistoryApi, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.event(id, eventId),
      queryFn: async () => toHistoryRecord(await api.getEvent(id, eventId)),
      staleTime: Infinity,
    }),
  patch: (api: SessionHistoryApi, id: string, eventId: number) =>
    queryOptions({
      queryKey: queryKeys.patch(id, eventId),
      queryFn: () => api.getPatch(id, eventId),
      staleTime: Infinity,
    }),
}
