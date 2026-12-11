import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { useXiApi } from '@/application/api-context'
import type {
  RunPageRequest,
  RunPage,
  SearchableMessages,
} from '@/application/read-models'
import {
  mergeRunPage,
  reconcileSearchableMessages,
  restoreDeferredMessages,
  retainInstructionText,
  type CachedSession,
} from '@/application/session-cache'
import { historyQueries } from './history'
import { queryKeys } from './keys'

export function useSearchableMessages(id: string, enabled: boolean, retainMessages: boolean) {
  const api = useXiApi().history
  const client = useQueryClient()
  const key = queryKeys.searchableMessages(id)
  return useQuery(
    historyQueries.searchableMessages(
      api,
      id,
      (entries) => reconcileSearchableMessages(entries, client.getQueryData<SearchableMessages>(key)),
      enabled,
      retainMessages,
    ),
  )
}

export function useDiscardSearchableMessages(id: string) {
  const client = useQueryClient()
  return useCallback(
    () => client.removeQueries({ queryKey: queryKeys.searchableMessages(id), type: 'inactive' }),
    [client, id],
  )
}

function mergeSearchText<T extends SearchableMessages>(snapshot: T, text: SearchableMessages): T {
  return {
    ...snapshot,
    runs: retainInstructionText(snapshot.runs, text.runs),
    events: restoreDeferredMessages(snapshot.events, text.events),
  }
}

export function useConversationNavigationQueries(id: string) {
  const api = useXiApi().history
  const client = useQueryClient()
  const snapshotKey = queryKeys.sessionSnapshot(id)
  const searchEntries = () =>
    client.getQueryData<SearchableMessages>(queryKeys.searchableMessages(id))

  return {
    searchEntries,
    restoreSearchText(text: SearchableMessages) {
      client.setQueryData<CachedSession>(
        snapshotKey,
        (snapshot) => snapshot && mergeSearchText(snapshot, text),
      )
    },
    readPage: (request: RunPageRequest) =>
      client.fetchQuery(historyQueries.runPage(api, id, request)),
    mergePage(
      result: RunPage,
      request: RunPageRequest,
      text?: SearchableMessages,
    ) {
      const snapshot = client.getQueryData<CachedSession>(snapshotKey)
      if (!snapshot) return true
      const merged = mergeRunPage(
        snapshot,
        text ? mergeSearchText(result, text) : result,
        request,
      )
      if (merged === snapshot && request.direction === 'latest') return false
      client.setQueryData<CachedSession>(snapshotKey, merged)
      return true
    },
  }
}
