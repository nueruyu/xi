import type { SessionHistoryApi } from '@xi/api-client'
import { toHistoryRecord } from '@/application/api-mapping'
import type {
  RunPageRequest,
  FullSessionHistory,
  RunPage,
  MessageTextPart,
  SearchableMessages,
} from '@/application/read-models'
import { queryOptions } from '@tanstack/react-query'
import { queryKeys } from './keys'
import type { MessageRef, ToolHistorySummary } from '@/domain/history'
import type { CachedSession } from '@/application/session-cache'
import { loadToolHistory } from './load-tool-history'
import {
  getToolPage,
  readSessionChanges,
  readRunPage,
  readFullSessionHistory,
  readLatestRunPage,
  readMessageText,
  readSearchableMessages,
} from './history-reads'

const historyCatchUpPollMs = 2000

export const historyQueries = {
  initialSnapshot: (
    api: Pick<SessionHistoryApi, 'getRunPage'>,
    id: string,
    reconcile: (snapshot: RunPage) => CachedSession,
  ) =>
    queryOptions({
      queryKey: queryKeys.sessionSnapshot(id),
      gcTime: 0,
      queryFn: async () => reconcile(await readLatestRunPage(api, id)),
    }),

  runPage: (api: SessionHistoryApi, id: string, request: RunPageRequest) =>
    queryOptions({
      queryKey: queryKeys.runPage(id, request),
      queryFn: () => readRunPage(api, id, request),
      gcTime: 0,
    }),

  sessionChanges: (api: SessionHistoryApi, id: string, open: boolean) =>
    queryOptions({
      queryKey: queryKeys.sessionChanges(id, open),
      queryFn: () => readSessionChanges(api, id),
      enabled: open,
      gcTime: 0,
    }),

  searchableMessages: (
    api: SessionHistoryApi,
    id: string,
    reconcile: (entries: SearchableMessages) => SearchableMessages,
    enabled: boolean,
    retainMessages: boolean,
  ) =>
    queryOptions({
      queryKey: retainMessages
        ? queryKeys.searchableMessages(id)
        : queryKeys.closedSearchableMessages(id),
      enabled,
      queryFn: async () => reconcile(await readSearchableMessages(api, id)),
      refetchOnWindowFocus: false,
      gcTime: retainMessages ? undefined : 0,
    }),

  sessionExport<T>(
    api: SessionHistoryApi,
    id: string,
    render: (snapshot: FullSessionHistory) => T,
  ) {
    return queryOptions({
      queryKey: queryKeys.sessionExport(id),
      queryFn: async () => render(await readFullSessionHistory(api, id)),
      gcTime: 0,
      refetchOnMount: 'always',
      refetchOnWindowFocus: false,
      refetchOnReconnect: false,
    })
  },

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
